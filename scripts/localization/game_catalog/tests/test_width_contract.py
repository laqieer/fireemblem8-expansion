"""Unit tests for the typed rendered-width and generated-wrap contract."""

from __future__ import annotations

import unittest
from pathlib import Path

from scripts.localization.game_locales.width_contract import (
    SubstitutionBounds,
    TextRenderer,
    TextWidthContractError,
    WidthMetrics,
    apply_width_contract,
    classify_targets,
    insert_safe_line_breaks,
    load_width_registry,
    validate_payload_width,
)
from scripts.localization.game_catalog.compiled_inputs import (
    DynamicTileAlloc,
    RendererConstraint,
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
        # Round-59 finding 4940283006: bytewise-ASCII consumers MUST reject visible multibyte
        # characters (e.g. Japanese '日' U+65E5 or UTF-8 'é' U+00E9) even when present in
        # localized cjk_widths (and even when max_pixels comfortably fits '???' = 18px),
        # while localized Text_DrawString (bytewise_ascii=False) accepts them and explicit
        # U+3000 remains allowed above.
        ja_nichi_metrics = WidthMetrics(
            locale="ja",
            style="system",
            ascii_widths=ascii_widths,
            cjk_widths={ord("日"): 12},
            native_english=False,
        )
        with self.assertRaisesRegex(
            TextWidthContractError, r"U\+65E5.*Text_DrawStringASCII"
        ):
            validate_payload_width(
                "日".encode("utf-8") + b"\x00",
                metrics=ja_nichi_metrics,
                max_pixels=240,
                source_name="ascii-ja-nichi",
                renderer=TextRenderer.TEXT,
                bytewise_ascii=True,
            )
        self.assertEqual(
            validate_payload_width(
                "日".encode("utf-8") + b"\x00",
                metrics=ja_nichi_metrics,
                max_pixels=240,
                source_name="localized-ja-nichi",
                renderer=TextRenderer.TEXT,
                bytewise_ascii=False,
            ),
            {"line_count": 1, "max_line_width": 12},
        )
        fr_accent_ascii = dict(ascii_widths)
        fr_accent_ascii[0xE9] = 6
        fr_metrics = WidthMetrics(
            locale="fr",
            style="system",
            ascii_widths=fr_accent_ascii,
            cjk_widths={ord("é"): 6},
            native_english=False,
        )
        with self.assertRaisesRegex(
            TextWidthContractError, r"U\+00E9.*Text_DrawStringASCII"
        ):
            validate_payload_width(
                "é".encode("utf-8") + b"\x00",
                metrics=fr_metrics,
                max_pixels=240,
                source_name="ascii-fr-utf8-e-acute",
                renderer=TextRenderer.TEXT,
                bytewise_ascii=True,
            )

    def test_talk_substitution_only_bubbles_and_empty_replacement_state(self):
        """PR #531 Review 6359930384 finding 4936581087: substitution-only Talk bubbles & empty state."""
        metrics = WidthMetrics(
            locale="fr",
            style="talk",
            ascii_widths={code: 10 for code in range(0x20, 0x7F)},
            cjk_widths={},
            native_english=False,
        )
        bounds_160 = SubstitutionBounds(
            tact_px=160,
            number_px=40,
            tact_scalars=(ord("A"),),
            number_scalars=(ord("0"),),
        )
        # 1. Two speakers each displaying only [Tact] (160px) MUST fit as two 160px bubbles
        #    and match the equivalent expanded Talk stream (native TalkInterpret semantics).
        two_tact = b"\x0a\x80\x20\x0b\x80\x20\x00"  # [OpenLeft][Tact][OpenRight][Tact][X]
        two_expanded = b"\x0a" + b"A" * 16 + b"\x0b" + b"A" * 16 + b"\x00"
        expected_two = validate_payload_width(
            two_expanded,
            metrics=metrics,
            max_pixels=240,
            source_name="talk-two-expanded",
            renderer=TextRenderer.TALK,
        )
        self.assertEqual(expected_two, {"line_count": 2, "max_line_width": 160})
        self.assertEqual(
            validate_payload_width(
                two_tact,
                metrics=metrics,
                max_pixels=240,
                source_name="talk-two-tact",
                renderer=TextRenderer.TALK,
                substitution_bounds=bounds_160,
            ),
            expected_two,
        )
        wrapped_two, inserted_two = insert_safe_line_breaks(
            two_tact,
            metrics=metrics,
            max_pixels=240,
            source_name="talk-two-tact-wrap",
            renderer=TextRenderer.TALK,
            substitution_bounds=bounds_160,
        )
        self.assertEqual((wrapped_two, inserted_two), (two_tact, 0))

        # Face-move control (0x80 0x0D [MoveRight]) between substitution-only bubbles matches expanded stream.
        move_tact = b"\x0a\x80\x20\x80\x0d\x80\x20\x00"
        move_expanded = b"\x0a" + b"A" * 16 + b"\x80\x0d" + b"A" * 16 + b"\x00"
        self.assertEqual(
            validate_payload_width(
                move_tact,
                metrics=metrics,
                max_pixels=240,
                source_name="talk-move-tact",
                renderer=TextRenderer.TALK,
                substitution_bounds=bounds_160,
            ),
            validate_payload_width(
                move_expanded,
                metrics=metrics,
                max_pixels=240,
                source_name="talk-move-expanded",
                renderer=TextRenderer.TALK,
            ),
        )

        # 2. Same speaker twice ([OpenLeft][Tact][OpenLeft][Tact][X]) MUST still reject as 320px!
        same_speaker_tact = b"\x0a\x80\x20\x0a\x80\x20\x00"
        same_speaker_expanded = b"\x0a" + b"A" * 16 + b"\x0a" + b"A" * 16 + b"\x00"
        for label, payload in (
            ("same-speaker-tact", same_speaker_tact),
            ("same-speaker-expanded", same_speaker_expanded),
        ):
            with self.assertRaisesRegex(TextWidthContractError, r"320px.*240px"):
                validate_payload_width(
                    payload,
                    metrics=metrics,
                    max_pixels=240,
                    source_name=label,
                    renderer=TextRenderer.TALK,
                    substitution_bounds=bounds_160,
                )

        # 3. Possible empty-replacement state MUST be preserved:
        #    [OpenLeft]A*15(150px)[OpenRight][Tact](100px)[OpenLeft]B*15(150px)[X]
        #    When [Tact] expands to "", Right never opens a bubble, so Left appends B*15 -> 300px > 240px!
        bounds_100 = SubstitutionBounds(
            tact_px=100,
            number_px=40,
            tact_scalars=(ord("A"),),
            number_scalars=(ord("0"),),
        )
        empty_risk = b"\x0a" + b"A" * 15 + b"\x0b\x80\x20\x0a" + b"B" * 15 + b"\x00"
        empty_expanded = b"\x0a" + b"A" * 15 + b"\x0b\x0a" + b"B" * 15 + b"\x00"
        for label, payload in (
            ("empty-tact-risk", empty_risk),
            ("empty-tact-expanded", empty_expanded),
        ):
            with self.assertRaisesRegex(TextWidthContractError, r"300px.*240px"):
                validate_payload_width(
                    payload,
                    metrics=metrics,
                    max_pixels=240,
                    source_name=label,
                    renderer=TextRenderer.TALK,
                    substitution_bounds=bounds_100,
                )

        # 4. [ClearFace] (0x11) closes active substitution-only speaker's bubble, while [ClearFace]
        #    on another speaker after a possibly-empty substitution preserves the open prior bubble!
        clear_same_tact = b"\x0a\x80\x20\x11\x0a" + b"B" * 16 + b"\x00"
        self.assertEqual(
            validate_payload_width(
                clear_same_tact,
                metrics=metrics,
                max_pixels=240,
                source_name="clearface-same-tact",
                renderer=TextRenderer.TALK,
                substitution_bounds=bounds_160,
            ),
            {"line_count": 2, "max_line_width": 160},
        )
        clear_other_empty_risk = b"\x0a" + b"A" * 15 + b"\x0b\x80\x20\x11\x0a" + b"B" * 15 + b"\x00"
        with self.assertRaisesRegex(TextWidthContractError, r"300px.*240px"):
            validate_payload_width(
                clear_other_empty_risk,
                metrics=metrics,
                max_pixels=240,
                source_name="clearface-other-empty-risk",
                renderer=TextRenderer.TALK,
                substitution_bounds=bounds_100,
            )

        # 5. [G] (0x80 0x05) is never empty (NumberToStringAscii emits >= 1 digit), so Right always opens.
        gold_between = b"\x0a" + b"A" * 15 + b"\x0b\x80\x05\x0a" + b"B" * 15 + b"\x00"
        self.assertEqual(
            validate_payload_width(
                gold_between,
                metrics=metrics,
                max_pixels=240,
                source_name="gold-never-empty",
                renderer=TextRenderer.TALK,
                substitution_bounds=bounds_100,
            ),
            {"line_count": 3, "max_line_width": 150},
        )

        # 6. Auto-wrapping wraps across the empty-replacement state so both expansions fit <= 240px.
        wrappable_empty = b"\x0a" + b"A" * 14 + b" \x0b\x80\x20\x0a" + b"B" * 15 + b"\x00"
        wrapped_e, ins_e = insert_safe_line_breaks(
            wrappable_empty,
            metrics=metrics,
            max_pixels=240,
            source_name="wrap-empty-risk",
            renderer=TextRenderer.TALK,
            substitution_bounds=bounds_100,
        )
        self.assertEqual(ins_e, 1)
        validate_payload_width(
            wrapped_e,
            metrics=metrics,
            max_pixels=240,
            source_name="wrap-empty-risk-post",
            renderer=TextRenderer.TALK,
            substitution_bounds=bounds_100,
        )
        validate_payload_width(
            wrapped_e.replace(b"\x80\x20", b""),
            metrics=metrics,
            max_pixels=240,
            source_name="wrap-empty-risk-expanded-empty",
            renderer=TextRenderer.TALK,
        )

    def test_dynamic_auto_div8_extended_controls_localized_vs_bytewise_english(self):
        """PR #531 Review 6359930384 finding 4936581135: token-aware localized vs bytewise EN dynamic sizing."""
        from unittest.mock import patch

        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        ascii_6 = {code: 6 for code in range(0x20, 0x80)}
        fr_m = WidthMetrics(
            locale="fr", style="system", ascii_widths=ascii_6, cjk_widths={}, native_english=False
        )
        en_m = WidthMetrics(
            locale="en", style="system", ascii_widths=ascii_6, cjk_widths={}, native_english=True
        )
        auto_alloc = (DynamicTileAlloc(kind="auto_div8", terms=("self",), const_px=7),)
        dyn_constraints = {
            1: (
                RendererConstraint(
                    style="system",
                    max_pixels=None,
                    max_lines=None,
                    dynamic_allocs=auto_alloc,
                    sources=("InitText(..., (GetStringTextLen(s) + 7) / 8)",),
                ),
            ),
        }

        def _run(payloads, *, locale, metrics, text_c=None, ascii_c=None, direct_sys=None):
            with patch(
                "scripts.localization.game_locales.width_contract.load_width_metrics",
                return_value=metrics,
            ):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale=locale,
                    target_payloads=payloads,
                    registry=registry,
                    event_root=None,
                    compiled_models=(),
                    compiled_direct_text_constraints=text_c or {},
                    compiled_direct_ascii_constraints=ascii_c or {},
                    compiled_direct_system=direct_sys or {},
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=frozenset(),
                    fixed_label_ids=frozenset(),
                    description_target_ids=frozenset(),
                    character_name_targets=(),
                    item_name_targets=(),
                    rewrite=False,
                    native_english=(locale == "en"),
                )

        # 1. Localized payloads with 0x00/0x01 inside valid extended/face controls MUST measure
        #    visible 'A' instead of raising "truncated extended control".
        for label, payload in (
            ("ext-80-00-02", b"\x80\x00\x02A\x00"),
            ("ext-80-01-02", b"\x80\x01\x02A\x00"),
            ("ext-80-02-00", b"\x80\x02\x00A\x00"),
            ("face-10-01-02", b"\x10\x01\x02A\x00"),
        ):
            with self.subTest(case=label):
                out_p, rep = _run(
                    (b"\x00", payload),
                    locale="fr",
                    metrics=fr_m,
                    text_c=dyn_constraints,
                    direct_sys={1: ("dyn",)},
                )
                self.assertEqual(out_p[1], payload)
                self.assertEqual(rep["records"][1]["max_line_width"], 6)

        # 2. Localized payload with 0x00/0x01 inside extended control PLUS a real [NL] (0x01)
        #    stops dynamic sizing at the real [NL] token (1 tile = 8px for 'A') and rejects line 2!
        with self.assertRaisesRegex(TextWidthContractError, r"60px.*8px"):
            _run(
                (b"\x00", b"\x80\x00\x02A\x01" + b"W" * 10 + b"\x00"),
                locale="fr",
                metrics=fr_m,
                text_c=dyn_constraints,
                direct_sys={1: ("dyn",)},
            )

        # 3. Bytewise English preserves raw 0x00/0x01 boundaries in GetStringTextLenASCII:
        #    `AAAAA\x80\x01\x02` + `B`*10 splits at raw 0x01 (allocating 5 tiles = 40px for `AAAAA\x80`),
        #    rejecting the full line (> 40px); and bytewise_ascii=True on `A\x80\x00\x02` + `B`*10
        #    stops cleanly at raw 0x00 (2 tiles = 16px for `A\x80`) without crashing.
        with self.assertRaisesRegex(TextWidthContractError, r"exceeding 40px"):
            _run(
                (b"\x00", b"AAAAA\x80\x01\x02" + b"B" * 10 + b"\x00"),
                locale="en",
                metrics=en_m,
                text_c=dyn_constraints,
                direct_sys={1: ("dyn-en",)},
            )
        ascii_dyn_constraints = {
            1: (
                RendererConstraint(
                    style="system",
                    max_pixels=None,
                    max_lines=1,
                    bytewise_ascii=True,
                    dynamic_allocs=auto_alloc,
                    sources=("InitText(..., (GetStringTextLen(s) + 7) / 8) + ASCII",),
                ),
            ),
        }
        _out_en, rep_en = _run(
            (b"\x00", b"A\x80\x00\x02" + b"B" * 10 + b"\x00"),
            locale="en",
            metrics=en_m,
            ascii_c=ascii_dyn_constraints,
        )
        self.assertEqual(rep_en["records"][1]["max_line_width"], 12)

    def test_dynamic_msg_alloc_uses_final_wrapped_table_self_and_cross_message(self):
        """PR #531 Review 6363679085 finding 4939788787: dynamic msg: terms measure post-wrap table."""
        from unittest.mock import patch

        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        # 'A' = 4px, ' ' = 4px, 'B' = 6px:
        # 30*'A' + ' ' (124px) + 35*'B' (210px) = 334px (> 240px) wraps to 124px + \x01 + 210px.
        # Runtime GetStringTextLen stops at \x01 -> (124 + 7) // 8 = 16 tiles = 128px!
        widths = {code: 6 for code in range(0x20, 0x80)}
        widths[ord("A")] = 4
        widths[ord(" ")] = 4
        fr_m = WidthMetrics(
            locale="fr", style="system", ascii_widths=widths, cjk_widths={}, native_english=False
        )

        def _run_wrap(payloads, *, text_c, direct_sys):
            with patch(
                "scripts.localization.game_locales.width_contract.load_width_metrics",
                return_value=fr_m,
            ):
                return apply_width_contract(
                    repo_root=ROOT,
                    locale="fr",
                    target_payloads=payloads,
                    registry=registry,
                    fallback_payloads=tuple(b"\x00" for _ in payloads),
                    event_root=None,
                    compiled_models=(),
                    compiled_direct_text_constraints=text_c,
                    compiled_direct_ascii_constraints={},
                    compiled_direct_system=direct_sys,
                    compiled_direct_talk={},
                    compiled_direct_box={},
                    compiled_direct_helpbox={},
                    compiled_direct_cg={},
                    compiled_direct_subtitle={},
                    compiled_ending_targets=frozenset(),
                    fixed_label_ids=frozenset(),
                    description_target_ids=frozenset(),
                    character_name_targets=(),
                    item_name_targets=(),
                    rewrite=True,
                    native_english=False,
                )

        wrapped_overflow_msg = b"A" * 30 + b" " + b"B" * 35 + b"\x00"  # 334px -> wraps to 124px + \x01 + 210px
        wrapped_fitting_msg = b"A" * 30 + b" " + b"B" * 20 + b"\x00"   # 244px > 240 -> wraps to 124px + \x01 + 120px

        # 1. Self-referencing `msg:1` allocation: wrapping leaves 124px line 1 (128px alloc) and
        #    210px line 2 -> MUST FAIL instead of measuring unwrapped 334px!
        self_dyn = {
            1: (
                RendererConstraint(
                    style="system",
                    max_pixels=None,
                    max_lines=None,
                    dynamic_allocs=(
                        DynamicTileAlloc(kind="auto_div8", terms=("msg:1",), const_px=7),
                    ),
                    sources=("InitText(&th, (GetStringTextLen(GetStringFromIndex(1)) + 7) / 8)",),
                ),
            ),
        }
        with self.assertRaisesRegex(TextWidthContractError, r"210px, exceeding 128px"):
            _run_wrap(
                (b"\x00", wrapped_overflow_msg),
                text_c=self_dyn,
                direct_sys={1: ("self-dyn",)},
            )
        # Positive self-referencing wrapped case: 124px + \x01 + 120px fits inside 128px allocation!
        out_self, rep_self = _run_wrap(
            (b"\x00", wrapped_fitting_msg),
            text_c=self_dyn,
            direct_sys={1: ("self-dyn",)},
        )
        self.assertEqual(out_self[1], b"A" * 30 + b" \x01" + b"B" * 20 + b"\x00")
        self.assertEqual(rep_self["records"][1]["generated_line_break_count"], 1)

        # 2. Cross-message forward reference (`target 1` allocates from `msg:2`, where target 2 > 1
        #    wraps to 124px + \x01 + 210px -> 128px alloc): 162px target 1 MUST FAIL, 120px target 1 PASSES!
        fwd_cross_dyn = {
            1: (
                RendererConstraint(
                    style="system",
                    max_pixels=None,
                    max_lines=1,
                    dynamic_allocs=(
                        DynamicTileAlloc(kind="auto_div8", terms=("msg:2",), const_px=7),
                    ),
                    sources=("InitText(&th, (GetStringTextLen(GetStringFromIndex(2)) + 7) / 8)",),
                ),
            ),
        }
        with self.assertRaisesRegex(TextWidthContractError, r"162px, exceeding 128px"):
            _run_wrap(
                (b"\x00", b"B" * 27 + b"\x00", wrapped_overflow_msg),
                text_c=fwd_cross_dyn,
                direct_sys={1: ("cross-fwd",), 2: ("wrappable-ref",)},
            )
        out_fwd, _ = _run_wrap(
            (b"\x00", b"B" * 20 + b"\x00", wrapped_overflow_msg),
            text_c=fwd_cross_dyn,
            direct_sys={1: ("cross-fwd",), 2: ("wrappable-ref",)},
        )
        self.assertEqual(out_fwd[2], b"A" * 30 + b" \x01" + b"B" * 35 + b"\x00")

        # 3. Cross-message backward reference (`target 2` allocates from `msg:1`, where target 1 < 2
        #    wraps to 124px\x01210px -> 128px alloc): 162px target 2 MUST FAIL, 120px target 2 PASSES!
        bwd_cross_dyn = {
            2: (
                RendererConstraint(
                    style="system",
                    max_pixels=None,
                    max_lines=1,
                    dynamic_allocs=(
                        DynamicTileAlloc(kind="auto_div8", terms=("msg:1",), const_px=7),
                    ),
                    sources=("InitText(&th, (GetStringTextLen(GetStringFromIndex(1)) + 7) / 8)",),
                ),
            ),
        }
        with self.assertRaisesRegex(TextWidthContractError, r"162px, exceeding 128px"):
            _run_wrap(
                (b"\x00", wrapped_overflow_msg, b"B" * 27 + b"\x00"),
                text_c=bwd_cross_dyn,
                direct_sys={1: ("wrappable-ref",), 2: ("cross-bwd",)},
            )
        _run_wrap(
            (b"\x00", wrapped_overflow_msg, b"B" * 20 + b"\x00"),
            text_c=bwd_cross_dyn,
            direct_sys={1: ("wrappable-ref",), 2: ("cross-bwd",)},
        )

        # 4. Cross-message `prior_terms` also reads the wrapped table: target 2 wraps from 338px
        #    (which would exceed u8 Text.x=255 if measured unwrapped!) to 124px line 1, so drawing
        #    target 2 first then 60px target 1 inside (124+60+7)//8 = 23 tiles (184px) PASSES,
        #    while 66px target 1 (124+66 = 190px > 184px) FAILS!
        prior_dyn = {
            1: (
                RendererConstraint(
                    style="system",
                    max_pixels=None,
                    max_lines=1,
                    dynamic_allocs=(
                        DynamicTileAlloc(
                            kind="auto_div8",
                            terms=("msg:2",),
                            const_px=67,  # (124 + 67) // 8 = 23 tiles = 184px; cursor = 124px -> 60px rem
                            prior_terms=("msg:2",),
                        ),
                    ),
                    sources=("prior draw msg:2 then target 1",),
                ),
            ),
        }
        _run_wrap(
            (b"\x00", b"B" * 10 + b"\x00", wrapped_overflow_msg),
            text_c=prior_dyn,
            direct_sys={1: ("prior-dyn",), 2: ("wrappable-ref",)},
        )
        with self.assertRaisesRegex(TextWidthContractError, r"66px, exceeding 60px"):
            _run_wrap(
                (b"\x00", b"B" * 11 + b"\x00", wrapped_overflow_msg),
                text_c=prior_dyn,
                direct_sys={1: ("prior-dyn",), 2: ("wrappable-ref",)},
            )

    def test_auto_div8_validates_every_reachable_correlated_and_minimum_allocation(self):
        """PR #531 Round-59 finding 4940283035: short runtime sizing inputs must not overrun."""
        from scripts.localization.game_catalog.compiled_inputs import (
            DynamicTileAlloc,
            RendererConstraint,
        )
        from scripts.localization.game_locales.width_contract import (
            apply_width_contract,
            load_width_registry,
        )

        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        ascii_6 = {c: 6 for c in range(0x20, 0x7F)}
        ascii_6[ord("i")] = 5  # 5px narrow glyph to test exact mod-8 interior residue
        font_metrics = {
            "ascii": {"system": ascii_6, "talk": ascii_6},
            "localized": {"fr": {"system": {}, "talk": {}}},
        }

        def _run_case(payloads, *, text_c, item_ids=(2, 3), direct_sys=None):
            return apply_width_contract(
                repo_root=ROOT,
                locale="fr",
                target_payloads=payloads,
                fallback_payloads=tuple(b"\x00" for _ in payloads),
                registry=registry,
                font_metrics=font_metrics,
                event_root=None,
                compiled_models=(),
                compiled_direct_text_constraints=text_c,
                compiled_direct_ascii_constraints={},
                compiled_direct_system=direct_sys or {1: ("dyn-case",)},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_subtitle={},
                compiled_ending_targets=frozenset(),
                fixed_label_ids=frozenset(),
                description_target_ids=frozenset(),
                character_name_targets=(),
                item_name_targets=item_ids,
                rewrite=False,
                native_english=False,
            )

        # 1. Exact Round-59 counterexample: 6px glyphs, two-row message `A[NL]AAAAAAAAAA`
        #    (6px line 1, 60px line 2) sized from its first line plus GetItemNameWithArticle(item)
        #    with item names ranging from 1 char (6px) to 8 chars (48px).
        #    Using max_tiles granted 88px ((6 + 48 + 30 + 7) // 8 * 8), admitting the 60px row;
        #    using the guaranteed minimum contribution rejects the 60px second row!
        indep_item_dyn = {
            1: (
                RendererConstraint(
                    style="system",
                    max_pixels=None,
                    max_lines=2,
                    dynamic_allocs=(
                        DynamicTileAlloc(
                            kind="auto_div8",
                            terms=("self", "helper:GetItemNameWithArticle"),
                            const_px=7,
                        ),
                    ),
                    sources=("InitText(&th, (GetStringTextLen(s) + GetStringTextLen(GetItemNameWithArticle(item, 0)) + 7) / 8)",),
                ),
            ),
        }
        item_short = b"X\x00"          # 1 char = 6px
        item_long = b"XXXXXXXX\x00"    # 8 chars = 48px
        with self.assertRaisesRegex(TextWidthContractError, r"60px, exceeding 8px"):
            _run_case(
                (b"\x00", b"A\x01AAAAAAAAAA\x00", item_short, item_long),
                text_c=indep_item_dyn,
            )
        # Positive control: both rows <= 8px (`A[NL]A`) fit even for the shortest runtime input.
        _run_case(
            (b"\x00", b"A\x01A\x00", item_short, item_long),
            text_c=indep_item_dyn,
        )

        # 2. Correlated allocation + prior_terms (DrawBattlePopup `msg:3` pattern):
        #    `terms=("msg:1", "helper:GetItemNameWithArticle")`, `const_px=27`, `cursor_px=20`,
        #    `prior_terms=("helper:GetItemNameWithArticle",)`, `center_slack_px=3`.
        #    Single-line `"broke!"` (36px) MUST pass (never mixes min_tiles with max prior!),
        #    while a two-row message with 35px line 1 (`AAAAA` + `i`) and 36px line 2 (`AAAAAA`)
        #    MUST fail because at interior item width X=1 (mod-8 worst residue), alloc_rem is 35px
        #    (even though both X=0 -> 36px and X=max -> 38px endpoints look >= 36px!).
        corr_item_dyn = {
            1: (
                RendererConstraint(
                    style="system",
                    max_pixels=None,
                    max_lines=2,
                    dynamic_allocs=(
                        DynamicTileAlloc(
                            kind="auto_div8",
                            terms=("msg:1", "helper:GetItemNameWithArticle"),
                            const_px=27,
                            cursor_px=20,
                            prior_terms=("helper:GetItemNameWithArticle",),
                            center_slack_px=3,
                        ),
                    ),
                    sources=("DrawBattlePopup correlated item prior + msg:1",),
                ),
            ),
        }
        _run_case(
            (b"\x00", b"broke!\x00", item_short, item_long),
            text_c=corr_item_dyn,
        )
        with self.assertRaisesRegex(TextWidthContractError, r"36px, exceeding 35px"):
            _run_case(
                (b"\x00", b"AAAAAi\x01AAAAAA\x00", item_short, item_long),
                text_c=corr_item_dyn,
            )

        # 3. Correlated `self` substitution on Line 1: `A[Tact]` (6..66px) single-line passes
        #    its own auto-sized allocation, while two-row `A[Tact][NL]AAAAAAAAAA` (60px row 2)
        #    fails because an empty `[Tact]` only allocates 8px for row 2!
        self_sub_dyn = {
            1: (
                RendererConstraint(
                    style="system",
                    max_pixels=None,
                    max_lines=2,
                    dynamic_allocs=(
                        DynamicTileAlloc(
                            kind="auto_div8",
                            terms=("self",),
                            const_px=7,
                        ),
                    ),
                    sources=("self-sized [Tact] draw",),
                ),
            ),
        }
        _run_case(
            (b"\x00", b"A\x80\x20\x00", item_short, item_long),
            text_c=self_sub_dyn,
        )
        with self.assertRaisesRegex(TextWidthContractError, r"60px, exceeding 8px"):
            _run_case(
                (b"\x00", b"A\x80\x20\x01AAAAAAAAAA\x00", item_short, item_long),
                text_c=self_sub_dyn,
            )

    def test_native_english_tab_in_replacement_names_is_renderer_specific(self):
        """PR #531 Review 6366198650 finding 4941896865: [TAB] inside [Item]/[Char*] uses renderer-specific widths."""
        from scripts.localization.game_locales.width_contract import (
            apply_width_contract,
            compute_substitution_bounds,
            load_width_registry,
        )

        # Native English font with 8px glyphs for ASCII + 0x81 and 0x40 ([TAB] = 0x81, 0x40).
        ascii_8 = {code: 8 for code in range(0x20, 0x7F)}
        ascii_8[0x81] = 8
        en_talk = WidthMetrics(
            locale="en",
            style="talk",
            ascii_widths=ascii_8,
            cjk_widths={},
            native_english=True,
        )
        # Target 1 = item name "[TAB]", target 2 = char name "[TAB]".
        tab_name = b"\x81\x40\x00"
        # 23 * 8px = 184px prefix + [Item] (0x80 0x22) / [Char0..3] (0x80 0x12..0x15):
        # - Talk: 184 + 6 = 190px (fits 240px and even 192px)
        # - Box/CG/HelpBox: 184 + (8 + 8) = 200px (exceeds 192px!)
        prefix_184 = b"A" * 23
        item_msg = prefix_184 + b"\x80\x22\x00"
        char0_msg = prefix_184 + b"\x80\x12\x00"
        char3_msg = prefix_184 + b"\x80\x15\x00"
        payloads = (b"\x00", tab_name, tab_name, item_msg, char0_msg, char3_msg)

        # 1. Explicit renderer argument and renderer-keyed lookup on compute_substitution_bounds.
        bounds_default = compute_substitution_bounds(
            ROOT,
            metrics=en_talk,
            target_payloads=payloads,
            character_name_ids=(2,),
            item_name_ids=(1,),
        )
        bounds_talk = compute_substitution_bounds(
            ROOT,
            metrics=en_talk,
            target_payloads=payloads,
            character_name_ids=(2,),
            item_name_ids=(1,),
            renderer=TextRenderer.TALK,
        )
        bounds_box = compute_substitution_bounds(
            ROOT,
            metrics=en_talk,
            target_payloads=payloads,
            character_name_ids=(2,),
            item_name_ids=(1,),
            renderer=TextRenderer.BOX,
        )
        self.assertEqual(bounds_talk.item_px, 6)
        self.assertEqual(bounds_talk.char_px, 6)
        self.assertEqual(bounds_box.item_px, 16)
        self.assertEqual(bounds_box.char_px, 16)
        self.assertEqual(bounds_default.item_width_for(TextRenderer.TALK), 6)
        self.assertEqual(bounds_default.char_width_for(TextRenderer.TALK), 6)
        for non_talk in (
            TextRenderer.BOX,
            TextRenderer.BOX_MEASURE,
            TextRenderer.CG,
            TextRenderer.CG_MEASURE,
            TextRenderer.HELPBOX,
            TextRenderer.TEXT,
            TextRenderer.SUBTITLE,
        ):
            self.assertEqual(bounds_default.item_width_for(non_talk), 16)
            self.assertEqual(bounds_default.char_width_for(non_talk), 16)

        # 2. Direct validate_payload_width: Talk passes at 190px; Box/CG/HelpBox reject at 200px > 192px.
        for label, msg in (("item", item_msg), ("char0", char0_msg), ("char3", char3_msg)):
            with self.subTest(case="direct-talk-pass", kind=label):
                st_talk = validate_payload_width(
                    msg,
                    metrics=en_talk,
                    max_pixels=240,
                    source_name=f"talk-{label}",
                    renderer=TextRenderer.TALK,
                    substitution_bounds=bounds_default,
                )
                self.assertEqual(st_talk["max_line_width"], 190)
            for non_talk in (
                TextRenderer.BOX,
                TextRenderer.BOX_MEASURE,
                TextRenderer.CG,
                TextRenderer.CG_MEASURE,
                TextRenderer.HELPBOX,
            ):
                with self.subTest(case="direct-non-talk-fail", kind=label, renderer=non_talk.value):
                    with self.assertRaisesRegex(TextWidthContractError, r"200px, exceeding 192px"):
                        validate_payload_width(
                            msg,
                            metrics=en_talk,
                            max_pixels=192,
                            source_name=f"{non_talk.value}-{label}",
                            renderer=non_talk,
                            substitution_bounds=bounds_default,
                        )
                    st_ok = validate_payload_width(
                        msg,
                        metrics=en_talk,
                        max_pixels=200,
                        source_name=f"{non_talk.value}-{label}-200",
                        renderer=non_talk,
                        substitution_bounds=bounds_default,
                    )
                    self.assertEqual(st_ok["max_line_width"], 200)

        # 3. End-to-end apply_width_contract(native_english=True): Talk passes (190px <= 240px),
        #    while Box, CG, and HelpBox fail (200px > 192px) for both [Item] and [Char0].
        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        font_metrics = {
            "ascii": {"system": ascii_8, "talk": ascii_8},
            "localized": {},
        }

        def _apply_native(
            *,
            direct_talk=None,
            direct_box=None,
            direct_cg=None,
            direct_cg_widths=None,
            direct_helpbox=None,
        ):
            return apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=payloads,
                registry=registry,
                font_metrics=font_metrics,
                event_root=None,
                compiled_models=(),
                compiled_direct_system={},
                compiled_direct_talk=direct_talk or {},
                compiled_direct_box=direct_box or {},
                compiled_direct_helpbox=direct_helpbox or {},
                compiled_direct_cg=direct_cg or {},
                compiled_direct_cg_widths=direct_cg_widths or {},
                compiled_direct_subtitle={},
                compiled_ending_targets=frozenset(),
                fixed_label_ids=frozenset((1, 2)),
                description_target_ids=frozenset(),
                character_name_targets=(2,),
                item_name_targets=(1,),
                rewrite=False,
                native_english=True,
            )

        _, rep_talk = _apply_native(
            direct_talk={3: ("talk-item",), 4: ("talk-char0",), 5: ("talk-char3",)}
        )
        self.assertEqual(rep_talk["records"][3]["max_line_width"], 190)
        self.assertEqual(rep_talk["records"][4]["max_line_width"], 190)
        self.assertEqual(rep_talk["records"][5]["max_line_width"], 190)

        for tid, label in ((3, "item"), (4, "char0"), (5, "char3")):
            for kw_name, extra in (
                ("direct_box", {}),
                ("direct_cg", {"direct_cg_widths": {tid: 192}}),
                ("direct_helpbox", {}),
            ):
                with self.subTest(case="apply-non-talk-fail", kind=label, surface=kw_name):
                    with self.assertRaisesRegex(TextWidthContractError, r"200px, exceeding 192px"):
                        _apply_native(**{kw_name: {tid: (f"{kw_name}-{label}",)}, **extra})

        # 4. Native font lacking 0x81: Talk still accepts [TAB] inside [Item]/[Char*] at 6px,
        #    while Box/CG/HelpBox reject the missing U+0081 glyph (matching direct [TAB] behavior).
        ascii_no_81 = {code: 8 for code in range(0x20, 0x7F)}
        en_no_81 = WidthMetrics(
            locale="en",
            style="talk",
            ascii_widths=ascii_no_81,
            cjk_widths={},
            native_english=True,
        )
        bounds_no_81 = compute_substitution_bounds(
            ROOT,
            metrics=en_no_81,
            target_payloads=payloads,
            character_name_ids=(2,),
            item_name_ids=(1,),
        )
        st_talk_no_81 = validate_payload_width(
            item_msg,
            metrics=en_no_81,
            max_pixels=240,
            source_name="talk-no-81",
            renderer=TextRenderer.TALK,
            substitution_bounds=bounds_no_81,
        )
        self.assertEqual(st_talk_no_81["max_line_width"], 190)
        with self.assertRaisesRegex(TextWidthContractError, r"U\+0081.*absent"):
            validate_payload_width(
                item_msg,
                metrics=en_no_81,
                max_pixels=240,
                source_name="box-no-81",
                renderer=TextRenderer.BOX,
                substitution_bounds=bounds_no_81,
            )

    def test_box_dialogue_row_capacity_and_page_scroll_transitions(self):
        """PR #531 Review 6367741677 finding 4943151112: BOX enforces initialized-row capacity
        and page/scroll transitions both directly and after generated wrapping.
        """
        from scripts.localization.game_catalog.control_streams import (
            EventContinuationModel,
            EventTextMode,
        )
        from scripts.localization.game_locales.width_contract import (
            WidthMetrics,
            apply_width_contract,
        )

        ascii_w = {code: 8 for code in range(0x20, 0x7F)}
        metrics = WidthMetrics(
            locale="en",
            style="talk",
            ascii_widths=ascii_w,
            cjk_widths={},
            native_english=False,
        )
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {"ja": {"system": {ord("あ"): 12}, "talk": {ord("あ"): 12}}},
        }
        registry = load_width_registry()

        # Direct validator checks for 3-row ordinary StartBoxDialogue capacity.
        # 1. 3 rows pass; 4 rows without page clear (`A[NL]A[NL]A[NL]A[X]`) and trailing [NL] fail!
        validate_payload_width(
            b"A\x01A\x01A\x00",
            metrics=metrics,
            max_pixels=192,
            max_lines=3,
            source_name="box-3-rows",
            renderer=TextRenderer.BOX,
        )
        for bad_label, bad_payload in (
            ("4-rows", b"A\x01A\x01A\x01A\x00"),
            ("trailing-nl-4th-row", b"A\x01B\x01C\x01\x00"),
            ("after-a-4-nls", b"A\x03\x01B\x01C\x01D\x01E\x00"),
            ("resize-4-rows", b"A\x01B\x01C\x14\x01D\x01E\x01F\x01G\x00"),
        ):
            with self.subTest(bad_case=bad_label):
                with self.assertRaisesRegex(TextWidthContractError, r"exceeding 3-row initialized capacity"):
                    validate_payload_width(
                        bad_payload,
                        metrics=metrics,
                        max_pixels=192,
                        max_lines=3,
                        source_name=f"box-{bad_label}",
                        renderer=TextRenderer.BOX,
                    )

        # 2. Valid page/scroll transitions on a 3-row box pass:
        #    - [A][NL] scrolls once unk_55 == current_line + 1
        #    - [2NL][NL] clears/scrolls back to row 0
        #    - [CloseSpeechFast] (0x14) clears and resizes to <= 3 rows
        for ok_label, ok_payload in (
            ("scroll-after-a", b"A\x01B\x01C\x03\x01D\x01E\x00"),
            ("page-clear-2nl", b"A\x01B\x01C\x03\x02\x01D\x01E\x01F\x00"),
            ("resize-3-rows", b"A\x01B\x14\x01C\x01D\x01E\x00"),
        ):
            with self.subTest(ok_case=ok_label):
                validate_payload_width(
                    ok_payload,
                    metrics=metrics,
                    max_pixels=192,
                    max_lines=3,
                    source_name=f"box-{ok_label}",
                    renderer=TextRenderer.BOX,
                )

        # 3. 2-row custom config rejects 3 rows and rejects [CloseSpeechFast] (clears texts[0..2]).
        validate_payload_width(
            b"A\x01B\x03\x01C\x00",
            metrics=metrics,
            max_pixels=192,
            max_lines=2,
            source_name="box-2-row-scroll",
            renderer=TextRenderer.BOX,
        )
        with self.assertRaisesRegex(TextWidthContractError, r"exceeding 2-row initialized capacity"):
            validate_payload_width(
                b"A\x01B\x01C\x00",
                metrics=metrics,
                max_pixels=192,
                max_lines=2,
                source_name="box-2-row-over",
                renderer=TextRenderer.BOX,
            )
        with self.assertRaisesRegex(TextWidthContractError, r"clears texts\[0\.\.2\]"):
            validate_payload_width(
                b"A\x14B\x00",
                metrics=metrics,
                max_pixels=192,
                max_lines=2,
                source_name="box-2-row-resize",
                renderer=TextRenderer.BOX,
            )

        # 4. End-to-end apply_width_contract:
        #    - ordinary direct StartBoxDialogue rejects A[NL]A[NL]A[NL]A[X]
        #    - generated wrapping introducing a 4th row on a 3-row box is rejected after wrapping
        #    - event mode 3 (TUTORIAL_BOX) allows 5 rows (and 6 scrolling rows), while modes 4/5 cap at 3
        def _run_box(
            payload: bytes,
            *,
            locale: str = "en",
            rewrite: bool = False,
            models=None,
            direct_box=None,
            direct_box_max_rows=None,
        ):
            return apply_width_contract(
                repo_root=ROOT,
                locale=locale,
                target_payloads=(b"\x00", payload),
                fallback_payloads=(b"\x00", b"ok\x00"),
                registry=registry,
                compiled_models=models if models is not None else {},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box=direct_box if direct_box is not None else {},
                compiled_direct_box_max_rows=direct_box_max_rows,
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

        with self.assertRaisesRegex(TextWidthContractError, r"exceeding 3-row initialized capacity"):
            _run_box(
                b"A\x01A\x01A\x01A\x00",
                direct_box={1: ("StartBoxDialogue consumer in test.c",)},
            )
        # 3 authored lines where line 3 is 21 * 12px = 252px > 192px -> wraps to 4 rows -> rejected!
        wrapped_4th_row = ("あ\x01あ\x01" + ("あ" * 21) + "\x00").encode("utf-8")
        with self.assertRaisesRegex(TextWidthContractError, r"exceeding 3-row initialized capacity"):
            _run_box(
                wrapped_4th_row,
                locale="ja",
                rewrite=True,
                direct_box={1: ("StartBoxDialogue consumer in test.c",)},
            )
        # Same wrapped 4-row payload PASSES under event mode 3 (TUTORIAL_BOX = 5 rows)!
        mode3_model = EventContinuationModel(
            target_id=1,
            start_kind="TEXTSHOW",
            continuation_count=0,
            source_path="test_ev.h",
            text_mode=EventTextMode.TUTORIAL_BOX,
        )
        _run_box(wrapped_4th_row, locale="ja", rewrite=True, models={1: (mode3_model,)})
        # Mode 3 also admits 6 scrolling rows (unk_55 clamps to 5 == initialized 5 rows)!
        _run_box(b"A\x01B\x01C\x01D\x01E\x01F\x00", models={1: (mode3_model,)})
        # Modes 4 (SOLO_BOX) and 5 (BOX_TYPE5) only initialize 3 rows and reject 4 rows!
        for mode_enum in (EventTextMode.SOLO_BOX, EventTextMode.BOX_TYPE5):
            with self.subTest(event_mode=mode_enum.name):
                m_3row = EventContinuationModel(
                    target_id=1,
                    start_kind="TEXTSHOW",
                    continuation_count=0,
                    source_path="test_ev.h",
                    text_mode=mode_enum,
                )
                with self.assertRaisesRegex(
                    TextWidthContractError, r"exceeding 3-row initialized capacity"
                ):
                    _run_box(b"A\x01A\x01A\x01A\x00", models={1: (m_3row,)})

    def test_width_registry_override_bounded_by_native_renderer_capacity(self):
        """PR #531 Review 6367741677 finding 4943151177: a project game-width-registry override
        raising BOX/HELPBOX/CG limits above native renderer hard caps (192px/160px) cannot widen
        wrapping or final validation past the renderer's native frame capacity.
        """
        import json
        import tempfile
        from scripts.localization.game_catalog.control_streams import (
            EventContinuationModel,
            EventTextMode,
        )
        from scripts.localization.game_locales.width_contract import (
            apply_width_contract,
        )

        # 7px per ASCII glyph -> 30 * 'A' = 210px (> 192px native BOX clamp, <= 240px override).
        ascii_w = {code: 7 for code in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": ascii_w, "talk": ascii_w},
            "localized": {
                "ja": {"system": {ord("あ"): 10}, "talk": {ord("あ"): 10}},
            },
        }
        base_doc = json.loads(
            (ROOT / "texts/locales/mapping/text_width_contexts.json").read_text(encoding="utf-8")
        )
        wide_doc = json.loads(json.dumps(base_doc))
        wide_doc["contexts"]["box_dialogue_192"]["max_pixels"] = 240
        wide_doc["contexts"]["cg_dialogue_160"]["max_pixels"] = 240
        narrow_doc = json.loads(json.dumps(base_doc))
        narrow_doc["contexts"]["box_dialogue_192"]["max_pixels"] = 160

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            wide_path = Path(tmp) / "wide_registry.json"
            wide_path.write_text(
                json.dumps(wide_doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            narrow_path = Path(tmp) / "narrow_registry.json"
            narrow_path.write_text(
                json.dumps(narrow_doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            wide_reg = load_width_registry(wide_path)
            narrow_reg = load_width_registry(narrow_path)

        def _apply(reg, payload: bytes, *, locale: str = "en", rewrite: bool = False, **extra):
            return apply_width_contract(
                repo_root=ROOT,
                locale=locale,
                target_payloads=(b"\x00", payload),
                fallback_payloads=(b"\x00", b"ok\x00"),
                registry=reg,
                compiled_models=extra.get("models", {}),
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box=extra.get("direct_box", {}),
                compiled_direct_helpbox=extra.get("direct_helpbox", {}),
                compiled_direct_cg=extra.get("direct_cg", {}),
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

        line_210px = (b"A" * 30) + b"\x00"  # unbreakable 210px > 192px native clamp
        ev_box_model = EventContinuationModel(
            target_id=1,
            start_kind="TEXTSHOW",
            continuation_count=0,
            source_path="test_ev.h",
            text_mode=EventTextMode.TUTORIAL_BOX,
        )
        # 1. Final validation rejects unbreakable 210px on direct BOX, event BOX, and HELPBOX
        #    even when wide_reg raises box_dialogue_192 to 240px!
        for label, extra in (
            ("direct-box", {"direct_box": {1: ("StartBoxDialogue consumer in test.c",)}}),
            ("event-box", {"models": {1: (ev_box_model,)}}),
            ("direct-helpbox", {"direct_helpbox": {1: ("StartHelpBoxTextInit consumer in test.c",)}}),
        ):
            with self.subTest(case=label):
                with self.assertRaisesRegex(TextWidthContractError, r"210px.*192px"):
                    _apply(wide_reg, line_210px, rewrite=False, **extra)

        # 2. Wrapping ALSO bounds by 192px: a wrappable 210px JA line (21 * 10px) wraps at <=192px!
        wrappable_210px = ("あ" * 21 + "\x00").encode("utf-8")
        wrapped_out, rep = _apply(
            wide_reg,
            wrappable_210px,
            locale="ja",
            rewrite=True,
            direct_box={1: ("StartBoxDialogue consumer in test.c",)},
        )
        self.assertIn(b"\x01", wrapped_out[1])
        self.assertLessEqual(rep["records"][1]["max_line_width"], 192)
        self.assertEqual(rep["records"][1]["generated_line_break_count"], 1)

        # 3. Event mode-2 CG (EventText_StartCgTextMsg fixed 160px) is also bounded to 160px
        #    even when wide_reg raises cg_dialogue_160 to 240px!
        ev_cg_model = EventContinuationModel(
            target_id=1,
            start_kind="TEXTSHOW",
            continuation_count=0,
            source_path="test_ev.h",
            text_mode=EventTextMode.CG,
        )
        line_175px = (b"A" * 25) + b"\x00"  # 25 * 7 = 175px > 160px
        with self.assertRaisesRegex(TextWidthContractError, r"175px.*160px"):
            _apply(wide_reg, line_175px, rewrite=False, models={1: (ev_cg_model,)})

        # 4. A project registry NARROWING box_dialogue_192 to 160px still enforces 160px!
        with self.assertRaisesRegex(TextWidthContractError, r"175px.*160px"):
            _apply(
                narrow_reg,
                line_175px,
                rewrite=False,
                direct_box={1: ("StartBoxDialogue consumer in test.c",)},
            )

    def test_review_6369484572_english_tact_cross_locale_utf8_byte_glyph_bounds(self):
        """PR #531 Review 6369484572 finding 4944497471: after switching from a CJK locale
        to English, [Tact] uses each UTF-8 byte's indexed glyph when present (falling back
        to '?' only when absent), so 1px ASCII + 16px 0xE3/0x81/0x82 bounds 10-byte
        `あああA` to 145px and rejects an overflowing HelpBox."""
        from scripts.localization.game_locales.width_contract import (
            apply_width_contract,
            compute_substitution_bounds,
            load_width_registry,
        )

        # 1. Exact finding scenario: 1px ASCII + 16px for 0xE3/0x81/0x82 (`あ` = E3 81 82).
        #    Valid 10-byte tactician name `あああA` renders at 3 * (16 + 16 + 16) + 1 = 145px.
        wide_utf8_bytes = {code: 1 for code in range(0x20, 0x7F)}
        wide_utf8_bytes.update({0xE3: 16, 0x81: 16, 0x82: 16})
        en_utf8_talk = WidthMetrics(
            locale="en",
            style="talk",
            ascii_widths=wide_utf8_bytes,
            cjk_widths={},
            native_english=False,
        )
        bounds_en_ja = compute_substitution_bounds(
            ROOT,
            metrics=en_utf8_talk,
            enabled_locales=("en", "ja"),
        )
        self.assertEqual(bounds_en_ja.tact_px, 145)
        for full_byte_renderer in (
            TextRenderer.HELPBOX,
            TextRenderer.BOX,
            TextRenderer.TALK,
            TextRenderer.CG,
            TextRenderer.TEXT,
            TextRenderer.SUBTITLE,
        ):
            self.assertEqual(bounds_en_ja.tact_width_for(full_byte_renderer), 145)
        # UTF-8 GetBoxDialogueSize / GetCgTextBoxDimensions measure byte 0 per scalar: 3*16 + 1 = 49px.
        self.assertEqual(bounds_en_ja.tact_width_for(TextRenderer.BOX_MEASURE), 49)
        self.assertEqual(bounds_en_ja.tact_width_for(TextRenderer.CG_MEASURE), 49)

        # Native English (non-UTF-8) BOX_MEASURE / CG_MEASURE step byte-by-byte: 145px.
        en_native_talk = WidthMetrics(
            locale="en",
            style="talk",
            ascii_widths=wide_utf8_bytes,
            cjk_widths={},
            native_english=True,
        )
        bounds_native_ja = compute_substitution_bounds(
            ROOT,
            metrics=en_native_talk,
            enabled_locales=("en", "ja"),
        )
        self.assertEqual(bounds_native_ja.tact_width_for(TextRenderer.BOX_MEASURE), 145)
        self.assertEqual(bounds_native_ja.tact_width_for(TextRenderer.CG_MEASURE), 145)

        # HelpBox: 48px ASCII + 145px [Tact] = 193px > 192px MUST fail; 47px + 145px = 192px passes.
        overflow_hb = (b"A" * 48) + b"\x80\x20\x00"
        exact_hb = (b"A" * 47) + b"\x80\x20\x00"
        st_exact = validate_payload_width(
            exact_hb,
            metrics=en_utf8_talk,
            max_pixels=192,
            source_name="en-hb-tact-exact",
            renderer=TextRenderer.HELPBOX,
            substitution_bounds=bounds_en_ja,
        )
        self.assertEqual(st_exact["max_line_width"], 192)
        with self.assertRaisesRegex(TextWidthContractError, r"193px, exceeding 192px"):
            validate_payload_width(
                overflow_hb,
                metrics=en_utf8_talk,
                max_pixels=192,
                source_name="en-hb-tact-overflow",
                renderer=TextRenderer.HELPBOX,
                substitution_bounds=bounds_en_ja,
            )

        # End-to-end apply_width_contract rejects overflowing HelpBox when JA is enabled,
        # and accepts it when only EN is enabled (tact_px = 10px -> 58px <= 192px).
        registry = load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json")
        font_metrics = {
            "ascii": {"system": wide_utf8_bytes, "talk": wide_utf8_bytes},
            "localized": {},
        }

        def _apply_hb(payload, *, enabled_locales):
            return apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00", payload),
                registry=registry,
                font_metrics=font_metrics,
                event_root=None,
                compiled_models=(),
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={1: ("StartHelpBox consumer in test.c",)},
                compiled_direct_cg={},
                compiled_direct_subtitle={},
                compiled_ending_targets=frozenset(),
                fixed_label_ids=frozenset(),
                description_target_ids=frozenset(),
                character_name_targets=(),
                item_name_targets=(),
                enabled_locales=enabled_locales,
                rewrite=False,
                native_english=False,
            )

        with self.assertRaisesRegex(TextWidthContractError, r"193px, exceeding 192px"):
            _apply_hb(overflow_hb, enabled_locales=("en", "ja"))
        _, rep_exact = _apply_hb(exact_hb, enabled_locales=("en", "ja"))
        self.assertEqual(rep_exact["records"][1]["max_line_width"], 192)
        _, rep_en_only = _apply_hb(overflow_hb, enabled_locales=("en",))
        self.assertEqual(rep_en_only["records"][1]["max_line_width"], 58)

        # 2. Partial byte table + '?' fallback:
        #    - 0xE3=16, 0x81/0x82/0x83 absent ('?'=2), 0x86=12 -> `う` (E3 81 86) = 30px ->
        #      `ううう?` = 3*30 + 2 = 92px (proving absent middle byte falls back to '?').
        #    - 0xE3=16, 0x82=12, '?'=2 -> `も` (E3 82 82) = 40px -> `ももも?` = 3*40 + 2 = 122px.
        partial_bytes = {code: (2 if code == 0x3F else 1) for code in range(0x20, 0x7F)}
        partial_bytes.update({0xE3: 16, 0x86: 12})
        en_partial = WidthMetrics(
            locale="en",
            style="talk",
            ascii_widths=partial_bytes,
            cjk_widths={},
            native_english=False,
        )
        bounds_partial = compute_substitution_bounds(
            ROOT, metrics=en_partial, enabled_locales=("en", "ja")
        )
        self.assertEqual(bounds_partial.tact_px, 92)
        self.assertEqual(bounds_partial.tact_width_for(TextRenderer.HELPBOX), 92)

        repeated_byte = {code: (2 if code == 0x3F else 1) for code in range(0x20, 0x7F)}
        repeated_byte.update({0xE3: 16, 0x82: 12})
        bounds_repeated = compute_substitution_bounds(
            ROOT,
            metrics=WidthMetrics(
                locale="en",
                style="talk",
                ascii_widths=repeated_byte,
                cjk_widths={},
                native_english=False,
            ),
            enabled_locales=("en", "ja"),
        )
        self.assertEqual(bounds_repeated.tact_px, 122)

        # 3. Localized EU (fr) decodes UTF-8 scalars via localized font / single '?' fallback,
        #    NEVER indexing raw UTF-8 bytes 0xE3/0x81/0x82 in the ASCII table.
        fr_metrics = WidthMetrics(
            locale="fr",
            style="talk",
            ascii_widths=wide_utf8_bytes,
            cjk_widths={},
            native_english=False,
        )
        bounds_fr = compute_substitution_bounds(
            ROOT, metrics=fr_metrics, enabled_locales=("en", "ja", "fr")
        )
        self.assertEqual(bounds_fr.tact_px, 10)  # 10 * 1px ASCII (3-byte fallback '?' is 1px <= 3*1)


    def test_multiline_wrap_tokenizes_input_once_linearly(self):
        from scripts.localization.game_locales import width_contract as wc

        # 20 authored lines x 36 CJK chars (288px each -> wraps twice per line at 120px)
        line = ("日" * 36).encode("utf-8")
        payload = b"\x01".join([line] * 20) + b"\x00"
        calls = 0
        total_bytes = 0
        orig_tokenize = wc._tokenize_payload

        def counting_tokenize(data, *args, **kwargs):
            nonlocal calls, total_bytes
            calls += 1
            total_bytes += len(data)
            return orig_tokenize(data, *args, **kwargs)

        wc._tokenize_payload = counting_tokenize
        try:
            wrapped, inserted = insert_safe_line_breaks(
                payload,
                metrics=self.metrics,
                max_pixels=120,
                source_name="linear_multiline",
            )
        finally:
            wc._tokenize_payload = orig_tokenize

        self.assertEqual(calls, 1)
        self.assertEqual(total_bytes, len(payload))
        self.assertGreaterEqual(inserted, 40)
        self.assertEqual(wrapped.replace(b"\x01", b""), payload.replace(b"\x01", b""))
        # Every resulting physical line fits strictly within 120px.
        wc.validate_payload_width(
            wrapped,
            metrics=self.metrics,
            max_pixels=120,
            source_name="linear_multiline",
        )

    def test_review_6370543403_utf8_english_rejects_multibyte_accented_chars(self):
        """PR #531 Review 6370543403 (4945359445): UTF-8 multilingual English must NOT
        measure multibyte accented chars (e.g. U+00E9 'é') via single-glyph high-byte
        lookup because Text_DrawCharacterAscii renders UTF-8 bytes individually."""
        ascii_w = {c: 6 for c in range(0x20, 0x7F)}
        ascii_w[0xE9] = 6  # high-byte entry present in native table
        utf8_en = WidthMetrics(
            locale="en",
            style="talk",
            ascii_widths=ascii_w,
            cjk_widths={},
            native_english=False,
        )
        native_en = WidthMetrics(
            locale="en",
            style="talk",
            ascii_widths=ascii_w,
            cjk_widths={},
            native_english=True,
        )
        # 30 UTF-8 'é' (60 bytes) would draw 360px byte-by-byte; UTF-8 English must reject it.
        with self.assertRaisesRegex(TextWidthContractError, r"U\+00E9.*absent"):
            validate_payload_width(
                ("é" * 30).encode("utf-8") + b"\x00",
                metrics=utf8_en,
                max_pixels=240,
                source_name="utf8_en_accent",
                renderer=TextRenderer.TALK,
            )
        # Native byte-glyph English (raw 0xE9 byte, 30 bytes = 180px <= 240px) still works.
        validate_payload_width(
            (b"\xe9" * 30) + b"\x00",
            metrics=native_en,
            max_pixels=240,
            source_name="native_en_highbyte",
            renderer=TextRenderer.TALK,
        )

    def test_review_6373607771_cg_and_box_yes_no_choice_post_cursor(self):
        """PR #531 Review 6373607771 finding 4947812995: CG (and sibling BOX) [Yes]/[No]
        StartYesNoChoice leaves Text.x after the second choice label (src/cgtext.c:1598-1717),
        NOT at 0. Visible suffixes after [Yes]/[No] without [NL]/[2NL] accumulate from that cursor."""
        from scripts.localization.game_locales.width_contract import (
            yes_no_choice_post_cursor,
        )

        # 1. Verify exact GetYesNoChoiceLabelLayout + StartYesNoChoiceWithLimit pixel arithmetic:
        #    normal: firstX=16, step=max(40, w0+18), secondX=16+step, cursor=secondX+w1.
        self.assertEqual(yes_no_choice_post_cursor(0, 0), 56)       # 16 + 40 + 0
        self.assertEqual(yes_no_choice_post_cursor(16, 11), 67)     # EN Yes(16)/No(11): 16 + 40 + 11
        self.assertEqual(yes_no_choice_post_cursor(16, 19), 75)     # EN Ask(16)/Exit(19): 16 + 40 + 19
        self.assertEqual(yes_no_choice_post_cursor(18, 27), 83)     # JA はい(18)/いいえ(27): 16 + 40 + 27
        self.assertEqual(yes_no_choice_post_cursor(26, 26), 86)     # ZH 是的(26)/不要(26): step=44, 16 + 44 + 26
        self.assertEqual(yes_no_choice_post_cursor(26, 26, limit=72), 72)  # tight 72px box shifts firstX=2, secondX=46
        self.assertEqual(yes_no_choice_post_cursor(26, 26, limit=64), 64)  # ultra-tight 64px box compacts step=38
        self.assertEqual(yes_no_choice_post_cursor(40, 20), 94)     # wide first: step=58, 16 + 58 + 20
        self.assertEqual(yes_no_choice_post_cursor(120, 120), 256)  # right=274>256 -> shift/compact to 256
        self.assertEqual(yes_no_choice_post_cursor(160, 120), 288)  # right=314>256 -> clamp firstX=0, step=168, cursor=288

        # 2. CG rendering in a 160px viewport with 6px 'A' glyphs (20 * 6px = 120px):
        ascii_w = {c: 6 for c in range(0x20, 0x7F)}
        cg_metrics = WidthMetrics(
            locale="en",
            style="talk",
            ascii_widths=ascii_w,
            cjk_widths={},
            native_english=False,
        )
        en_yes_no_cursor = yes_no_choice_post_cursor(16, 11)  # 67px

        for choice_byte, label in ((b"\x18", "Yes"), (b"\x19", "No")):
            with self.subTest(choice=label):
                # (a) [Yes]/[No] + 120px visible suffix (no newline/page clear) MUST be rejected!
                with self.assertRaisesRegex(TextWidthContractError, r"187px.*160px"):
                    validate_payload_width(
                        choice_byte + b"A" * 20 + b"\x00",
                        metrics=cg_metrics,
                        max_pixels=160,
                        source_name=f"cg-{label}-120px-overflow",
                        renderer=TextRenderer.CG,
                        choice_post_cursor=en_yes_no_cursor,
                    )
                # Even without explicit choice_post_cursor, minimum layout cursor (56px) rejects 120px!
                with self.assertRaisesRegex(TextWidthContractError, r"176px.*160px"):
                    validate_payload_width(
                        choice_byte + b"A" * 20 + b"\x00",
                        metrics=cg_metrics,
                        max_pixels=160,
                        source_name=f"cg-{label}-120px-default-overflow",
                        renderer=TextRenderer.CG,
                    )

                # (b) [Yes]/[No] followed by [NL], [2NL], or [A][2NL] + 120px on next row/page is ADMITTED!
                for sep_name, sep_bytes in (
                    ("NL", b"\x01"),
                    ("2NL", b"\x02"),
                    ("A+2NL", b"\x03\x02"),
                ):
                    st = validate_payload_width(
                        choice_byte + sep_bytes + b"A" * 20 + b"\x00",
                        metrics=cg_metrics,
                        max_pixels=160,
                        source_name=f"cg-{label}-{sep_name}-120px-ok",
                        renderer=TextRenderer.CG,
                        choice_post_cursor=en_yes_no_cursor,
                    )
                    self.assertEqual(st["max_line_width"], 120)

                # (c) [Yes]/[No] + [A] alone does NOT clear or advance the row in src/cgtext.c:1396-1415!
                with self.assertRaisesRegex(TextWidthContractError, r"187px.*160px"):
                    validate_payload_width(
                        choice_byte + b"\x03" + b"A" * 20 + b"\x00",
                        metrics=cg_metrics,
                        max_pixels=160,
                        source_name=f"cg-{label}-A-no-clear-overflow",
                        renderer=TextRenderer.CG,
                        choice_post_cursor=en_yes_no_cursor,
                    )

                # (d) Tiny suffix after [Yes]/[No] matches exact cursor arithmetic:
                #     67px + 15*6px(90px) = 157px <= 160px (admitted), + 1*3px(3px) = 160px (exact),
                #     + 16*6px(96px) = 163px > 160px (rejected).
                exact_metrics = WidthMetrics(
                    locale="en",
                    style="talk",
                    ascii_widths={**ascii_w, ord("!"): 3},
                    cjk_widths={},
                    native_english=False,
                )
                st_fit = validate_payload_width(
                    choice_byte + b"A" * 15 + b"!" + b"\x00",
                    metrics=exact_metrics,
                    max_pixels=160,
                    source_name=f"cg-{label}-exact-160",
                    renderer=TextRenderer.CG,
                    choice_post_cursor=en_yes_no_cursor,
                )
                self.assertEqual(st_fit["max_line_width"], 160)
                with self.assertRaisesRegex(TextWidthContractError, r"163px.*160px"):
                    validate_payload_width(
                        choice_byte + b"A" * 16 + b"\x00",
                        metrics=exact_metrics,
                        max_pixels=160,
                        source_name=f"cg-{label}-over-163",
                        renderer=TextRenderer.CG,
                        choice_post_cursor=en_yes_no_cursor,
                    )

                # (e) Sibling BOX renderer (src/helpbox.c:1847-1865 calls StartYesNoChoice on current_line):
                #     67px + 21*6px(126px) = 193px > 192px is REJECTED; [NL] resets cursor to 0 (ADMITTED).
                with self.assertRaisesRegex(TextWidthContractError, r"193px.*192px"):
                    validate_payload_width(
                        b"Q\x01" + choice_byte + b"A" * 21 + b"\x00",
                        metrics=cg_metrics,
                        max_pixels=192,
                        source_name=f"box-{label}-over-193",
                        renderer=TextRenderer.BOX,
                        choice_post_cursor=en_yes_no_cursor,
                    )
                st_box_fit = validate_payload_width(
                    b"Q\x01" + choice_byte + b"A" * 20 + b"\x00",
                    metrics=cg_metrics,
                    max_pixels=192,
                    source_name=f"box-{label}-fit-187",
                    renderer=TextRenderer.BOX,
                    choice_post_cursor=en_yes_no_cursor,
                )
                self.assertEqual(st_box_fit["max_line_width"], 187)
                st_box_nl = validate_payload_width(
                    b"Q\x01" + choice_byte + b"\x01" + b"A" * 25 + b"\x00",
                    metrics=cg_metrics,
                    max_pixels=192,
                    source_name=f"box-{label}-nl-150-ok",
                    renderer=TextRenderer.BOX,
                    choice_post_cursor=en_yes_no_cursor,
                )
                self.assertEqual(st_box_nl["max_line_width"], 150)

                # (f) Auto-wrapper insert_safe_line_breaks respects post-choice cursor too!
                #     67px + 16*6px = 163px exceeds 160px at the 16th 'A' with no break point.
                with self.assertRaisesRegex(TextWidthContractError, r"163px.*160px"):
                    insert_safe_line_breaks(
                        choice_byte + b"A" * 20 + b"\x00",
                        metrics=cg_metrics,
                        max_pixels=160,
                        source_name=f"cg-{label}-wrap-unbreakable",
                        renderer=TextRenderer.CG,
                        choice_post_cursor=en_yes_no_cursor,
                    )
                wrapped, added = insert_safe_line_breaks(
                    choice_byte + b"AA " + b"B" * 20 + b"\x00",
                    metrics=cg_metrics,
                    max_pixels=160,
                    source_name=f"cg-{label}-wrap-breakable",
                    renderer=TextRenderer.CG,
                    choice_post_cursor=en_yes_no_cursor,
                )
                self.assertEqual(added, 1)
                self.assertEqual(wrapped, choice_byte + b"AA \x01" + b"B" * 20 + b"\x00")

    def test_review_6384963571_native_renderer_style_ignores_registry_style_override(self):
        """PR #531 Review 6384963571 finding 4957129294: native CG, BOX/HELPBOX, TALK, and
        SUBTITLE renderers select Talk glyphs regardless of a project registry's context
        style override, while explicit inherited-font BOX_MEASURE(style='system') is preserved."""
        import json
        import tempfile
        from scripts.localization.game_catalog.control_streams import (
            EventContinuationModel,
            EventTextMode,
        )
        from scripts.localization.game_locales.width_contract import (
            apply_width_contract,
            classify_targets,
            load_width_registry,
        )

        # Exact finding metrics: System 'A' = 6px (25 * 6 = 150px <= 160px),
        # Talk 'A' = 10px (25 * 10 = 250px > 160px / 192px / 240px).
        sys_ascii = {c: 6 for c in range(0x20, 0x7F)}
        talk_ascii = {c: 10 for c in range(0x20, 0x7F)}
        synth_fonts = {
            "ascii": {"system": sys_ascii, "talk": talk_ascii},
            "localized": {},
        }
        base_doc = json.loads(
            (ROOT / "texts/locales/mapping/text_width_contexts.json").read_text(encoding="utf-8")
        )
        # Override EVERY Talk-native context's registry style to "system"!
        sys_override_doc = json.loads(json.dumps(base_doc))
        for ctx_name in (
            "cg_dialogue_160",
            "box_dialogue_192",
            "talk_dialogue_240",
            "subtitle_help_scroll",
        ):
            sys_override_doc["contexts"][ctx_name]["style"] = "system"

        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            reg_path = Path(tmp) / "sys_override_registry.json"
            reg_path.write_text(
                json.dumps(sys_override_doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            override_reg = load_width_registry(reg_path)

        ev_cg = EventContinuationModel(
            target_id=1,
            start_kind="TEXTSHOW",
            continuation_count=0,
            source_path="test_ev.h",
            text_mode=EventTextMode.CG,
        )
        ev_box = EventContinuationModel(
            target_id=2,
            start_kind="TEXTSHOW",
            continuation_count=0,
            source_path="test_ev.h",
            text_mode=EventTextMode.TUTORIAL_BOX,
        )
        ev_talk = EventContinuationModel(
            target_id=3,
            start_kind="TEXTSHOW",
            continuation_count=0,
            source_path="test_ev.h",
            text_mode=EventTextMode.TALK,
        )
        classified, _ = classify_targets(
            ROOT,
            registry=override_reg,
            target_count=6,
            compiled_models={1: (ev_cg,), 2: (ev_box,), 3: (ev_talk,)},
            compiled_direct_system={},
            compiled_direct_talk={},
            compiled_direct_box={},
            compiled_direct_helpbox={4: ("StartHelpBoxTextInit in test.c",)},
            compiled_direct_cg={},
            compiled_direct_subtitle={5: ("StartSubtitleHelp in test.c",)},
            compiled_ending_targets=(),
            compiled_ending_title_targets=(),
            compiled_ending_body_targets=(),
            compiled_helpbox_max_lines={},
            fixed_label_ids=(),
            description_target_ids=(),
        )
        # 1. CG & CG_MEASURE use "talk", ignoring cg_dialogue_160.style == "system".
        self.assertEqual(
            {(r.renderer, r.style) for r in classified[1]},
            {(TextRenderer.CG, "talk"), (TextRenderer.CG_MEASURE, "talk")},
        )
        # 2. BOX uses "talk"; BOX_MEASURE keeps BOTH Talk measurement AND explicit inherited "system".
        self.assertEqual(
            {(r.renderer, r.style) for r in classified[2]},
            {
                (TextRenderer.BOX, "talk"),
                (TextRenderer.BOX_MEASURE, "talk"),
                (TextRenderer.BOX_MEASURE, "system"),
            },
        )
        # 3. TALK, HELPBOX, and SUBTITLE all resolve to "talk".
        self.assertEqual({(r.renderer, r.style) for r in classified[3]}, {(TextRenderer.TALK, "talk")})
        self.assertEqual(
            {(r.renderer, r.style) for r in classified[4]},
            {(TextRenderer.HELPBOX, "talk"), (TextRenderer.BOX_MEASURE, "talk")},
        )
        self.assertEqual(
            {(r.renderer, r.style) for r in classified[5]},
            {(TextRenderer.SUBTITLE, "talk")},
        )

        # 4. End-to-end apply_width_contract rejects 25 'A's (150px System, 250px Talk)
        #    for CG (160px), BOX (192px), HELPBOX (192px), and TALK (240px), and rejects
        #    45 'A's (270px System <= 400px, 450px Talk > 2-slot/13-sprite limit) for SUBTITLE!
        payload_25a = (b"A" * 25) + b"\x00"
        payload_45a = (b"A" * 45) + b"\x00"
        cases = (
            ("cg", payload_25a, {"compiled_models": {1: (ev_cg,)}}, r"250px.*160px"),
            ("box", payload_25a, {"compiled_models": {1: (ev_box,)}}, r"250px.*192px"),
            ("helpbox", payload_25a, {"compiled_direct_helpbox": {1: ("StartHelpBoxTextInit in test.c",)}}, r"250px.*192px"),
            ("talk", payload_25a, {"compiled_models": {1: (ev_talk,)}}, r"250px.*240px"),
            ("subtitle", payload_45a, {"compiled_direct_subtitle": {1: ("StartSubtitleHelp in test.c",)}}, r"subtitle.*(slot 2|sprite segments)"),
        )
        for name, payload, extra, pattern in cases:
            with self.subTest(renderer=name):
                with self.assertRaisesRegex(TextWidthContractError, pattern):
                    apply_width_contract(
                        repo_root=ROOT,
                        locale="en",
                        target_payloads=(b"\x00", payload),
                        fallback_payloads=(b"\x00", b"ok\x00"),
                        registry=override_reg,
                        compiled_models=extra.get("compiled_models", {}),
                        compiled_direct_system={},
                        compiled_direct_talk={},
                        compiled_direct_box={},
                        compiled_direct_helpbox=extra.get("compiled_direct_helpbox", {}),
                        compiled_direct_cg={},
                        compiled_direct_subtitle=extra.get("compiled_direct_subtitle", {}),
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

    def test_review_6385814332_cg_choice_limited_to_displayed_rows(self):
        """PR #531 Review 6385814332 finding 4957838409: CgText_Display draws full rows only
        while iy < boxHeight / 2 (src/cgtext.c:1094), so a 20x2-tile CG box (displayed row 0)
        MUST reject Q[Yes]/Q[No] at thIndex=1, while a 20x4-tile CG box (displayed rows 0..1)
        admits Q[Yes]/Q[No] and rejects L1[NL]L2[Yes] at thIndex=2."""
        ascii_w = {c: 6 for c in range(0x20, 0x7F)}
        cg_metrics = WidthMetrics("en", "talk", ascii_w, {}, native_english=True)
        for choice_byte, label in ((b"\x18", "Yes"), (b"\x19", "No")):
            with self.subTest(choice=label):
                # Height-2 rejection: displayed row is 0..0; Q[Yes]/[No] advances thIndex to 1 (invisible!).
                with self.assertRaisesRegex(
                    TextWidthContractError,
                    r"CG choice opcode 0x1[89] advances thIndex to 1, exceeding displayed CgTextSt\.texts rows 0\.\.0 \(boxHeight=2\)",
                ):
                    validate_payload_width(
                        b"Q" + choice_byte + b"\x00",
                        metrics=cg_metrics,
                        max_pixels=160,
                        source_name=f"cg-h2-{label}-invisible",
                        renderer=TextRenderer.CG,
                        cg_box_height=2,
                    )
                # Height-4 positive control: displayed rows are 0..1; Q[Yes]/[No] lands on visible row 1!
                validate_payload_width(
                    b"Q" + choice_byte + b"\x00",
                    metrics=cg_metrics,
                    max_pixels=160,
                    source_name=f"cg-h4-{label}-visible",
                    renderer=TextRenderer.CG,
                    cg_box_height=4,
                )
                # Height-4 rejection after [NL]: L1[NL]L2[Yes]/[No] advances thIndex to 2 (invisible!).
                with self.assertRaisesRegex(
                    TextWidthContractError,
                    r"CG choice opcode 0x1[89] advances thIndex to 2, exceeding displayed CgTextSt\.texts rows 0\.\.1 \(boxHeight=4\)",
                ):
                    validate_payload_width(
                        b"L1\x01L2" + choice_byte + b"\x00",
                        metrics=cg_metrics,
                        max_pixels=160,
                        source_name=f"cg-h4-nl-{label}-invisible",
                        renderer=TextRenderer.CG,
                        cg_box_height=4,
                    )

    def test_review_6387327149_auto_sized_cg_validates_choices_against_measured_box_width(self):
        """PR #531 Review 6387327149 finding 4959056351: auto-sized CG boxes derive
        boxWidth = (GetCgTextBoxDimensions.width + 7) // 8 (src/cgtext.c:302-308) while
        ignoring choice labels, so rendered rows (including choices, choice suffixes, and
        [A] continuations) MUST fit within boxWidth * 8 px."""
        from scripts.localization.game_locales.width_contract import (
            yes_no_choice_post_cursor,
        )

        ascii_w = {c: 6 for c in range(0x20, 0x7F)}
        cg_metrics = WidthMetrics("en", "talk", ascii_w, {}, native_english=True)
        en_cursor = yes_no_choice_post_cursor(16, 11)  # 67px

        for choice_byte, label in ((b"\x18", "Yes"), (b"\x19", "No")):
            with self.subTest(choice=label):
                # 1. With issue #658 GetCgTextBoxDimensions() sizing for choice labels,
                #    A[Yes]/[No][X] expands auto box width to ((67+7)//8)*8 = 72px -> ADMITTED!
                validate_payload_width(
                    b"A" + choice_byte + b"\x00",
                    metrics=cg_metrics,
                    max_pixels=224,
                    source_name=f"cg-auto-short-{label}-sized",
                    renderer=TextRenderer.CG,
                    cg_auto_size=True,
                    choice_post_cursor=en_cursor,
                )
                # 1b. Right-aligned anchor at x=10 with 86px zh-Hans choices widens boxWidth
                #     to 11 tiles (88px), wrapping past left edge (visible=0px) -> REJECTED!
                zh_cursor = yes_no_choice_post_cursor(26, 26)  # 86px
                with self.assertRaisesRegex(TextWidthContractError, r"24px.*exceeding 0px"):
                    validate_payload_width(
                        b"AAAA" + choice_byte + b"\x00",
                        metrics=cg_metrics,
                        max_pixels=224,
                        source_name=f"cg-auto-right-anchor-{label}-wrap",
                        renderer=TextRenderer.CG,
                        cg_auto_size=True,
                        cg_auto_right_anchors=((10, 0),),
                        choice_post_cursor=zh_cursor,
                    )
                # 2. Sufficiently wide prompt: 12 * 6px = 72px -> auto box width = 72px >= 67px -> ADMITTED!
                validate_payload_width(
                    b"A" * 12 + choice_byte + b"\x00",
                    metrics=cg_metrics,
                    max_pixels=224,
                    source_name=f"cg-auto-wide-{label}-ok",
                    renderer=TextRenderer.CG,
                    cg_auto_size=True,
                    choice_post_cursor=en_cursor,
                )
                # 3. Choice suffix overflowing the 72px auto-box (67px + 2*6px = 79px > 72px) -> REJECTED!
                with self.assertRaisesRegex(TextWidthContractError, r"79px.*72px"):
                    validate_payload_width(
                        b"A" * 12 + choice_byte + b"BB\x00",
                        metrics=cg_metrics,
                        max_pixels=224,
                        source_name=f"cg-auto-wide-{label}-suffix-clip",
                        renderer=TextRenderer.CG,
                        cg_auto_size=True,
                        choice_post_cursor=en_cursor,
                    )
                # 4. Short prompt with choice suffix overflowing the choice-sized 72px box -> REJECTED!
                with self.assertRaisesRegex(TextWidthContractError, r"79px.*72px"):
                    validate_payload_width(
                        b"A" * 10 + choice_byte + b"BB\x00",
                        metrics=cg_metrics,
                        max_pixels=224,
                        source_name=f"cg-auto-short-suffix-{label}-clip",
                        renderer=TextRenderer.CG,
                        cg_auto_size=True,
                        choice_post_cursor=en_cursor,
                    )
                # 4b. Talk choice advances are tracked per pair: wide Buy/Sell (178px)
                #     does NOT reject a valid 96px + [Yes] (224px <= 240px) line, while
                #     a 96px + [BuySell] (274px > 240px) line IS rejected!
                validate_payload_width(
                    b"A" * 16 + choice_byte + b"\x00",
                    metrics=cg_metrics,
                    max_pixels=240,
                    source_name=f"talk-yesno-not-inflated-by-buysell-{label}",
                    renderer=TextRenderer.TALK,
                    talk_yes_no_advance=128,
                    talk_buy_sell_advance=178,
                )
                with self.assertRaisesRegex(TextWidthContractError, r"274px.*240px"):
                    validate_payload_width(
                        b"A" * 16 + b"\x1A\x00",
                        metrics=cg_metrics,
                        max_pixels=240,
                        source_name=f"talk-wide-buysell-overflow-{label}",
                        renderer=TextRenderer.TALK,
                        talk_yes_no_advance=128,
                        talk_buy_sell_advance=178,
                    )
                # 4c. Measurement renderers (CG_MEASURE / BOX_MEASURE) report unbounded
                #     choice required width when max_pixels is None AND enforce explicit
                #     max_pixels limits when provided!
                for meas_renderer in (TextRenderer.CG_MEASURE, TextRenderer.BOX_MEASURE):
                    meas = validate_payload_width(
                        b"A" + choice_byte + b"\x00",
                        metrics=cg_metrics,
                        max_pixels=None,
                        source_name=f"measure-choice-width-{meas_renderer.value}-{label}",
                        renderer=meas_renderer,
                        choice_measure_width=zh_cursor,
                    )
                    self.assertEqual(meas["max_line_width"], zh_cursor)
                    with self.assertRaisesRegex(TextWidthContractError, r"86px.*72px"):
                        validate_payload_width(
                            b"A" + choice_byte + b"\x00",
                            metrics=cg_metrics,
                            max_pixels=72,
                            source_name=f"measure-choice-limit-{meas_renderer.value}-{label}",
                            renderer=meas_renderer,
                            choice_measure_width=zh_cursor,
                        )

        # 4d. Compact paired Talk choice check in apply_width_contract:
        #     16px (4 * 4px 'i') + 216px (36 * 6px 'A') compacts to step=24 -> 240px <= 240px (ADMITTED!),
        #     while 16px + 220px (36 * 6px 'A' + 4px 'i') -> 244px > 240px (REJECTED!).
        from scripts.localization.game_locales.width_contract import (
            apply_width_contract,
            load_width_registry,
        )

        compact_ascii = {c: 6 for c in range(0x20, 0x7F)}
        compact_ascii[ord("i")] = 4
        compact_fonts = {
            "ascii": {"system": compact_ascii, "talk": compact_ascii},
            "localized": {},
            "inputs": {"source": "test"},
        }
        reg = load_width_registry()
        apply_width_contract(
            repo_root=ROOT,
            locale="en",
            target_payloads=(b"\x00", b"iiii\x00", (b"A" * 36) + b"\x00"),
            registry=reg,
            compiled_models={},
            compiled_direct_system={},
            compiled_direct_talk={},
            compiled_choice_pairs=((1, 2),),
            compiled_talk_yes_no_choice_pairs=((1, 2),),
            compiled_talk_buy_sell_choice_pairs=(),
            compiled_cg_choice_pairs=(),
            compiled_box_choice_pairs=(),
            compiled_direct_box={},
            compiled_direct_helpbox={},
            compiled_direct_cg={},
            compiled_direct_subtitle={},
            compiled_ending_targets=(),
            fixed_label_ids=(),
            description_target_ids=(),
            character_name_targets=(),
            item_name_targets=(),
            font_metrics=compact_fonts,
            rewrite=False,
            native_english=False,
        )
        with self.assertRaisesRegex(TextWidthContractError, r"244px.*240px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00", b"iiii\x00", (b"A" * 36) + b"i\x00"),
                registry=reg,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_choice_pairs=((1, 2),),
                compiled_talk_yes_no_choice_pairs=((1, 2),),
                compiled_talk_buy_sell_choice_pairs=(),
                compiled_cg_choice_pairs=(),
                compiled_box_choice_pairs=(),
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=compact_fonts,
                rewrite=False,
                native_english=False,
            )

        # 4e. Correlated CG auto-size per choice pair: pair (74, 74) sizes an 80px box where
        #     74 + 6 = 80px fits, while pair (67, 67) sizes a 72px box where 67 + 6 = 73px clips!
        #     Taking max across pairs (80px box) would mask pair (67, 67)'s clip; correlated
        #     per-pair validation MUST reject it (73px > 72px) while admitting valid prompts.
        validate_payload_width(
            b"A\x18\x00",
            metrics=cg_metrics,
            max_pixels=224,
            source_name="cg-auto-correlated-pair-valid",
            renderer=TextRenderer.CG,
            cg_auto_size=True,
            choice_pair_widths=((67, 67), (74, 74)),
        )
        with self.assertRaisesRegex(TextWidthContractError, r"73px.*72px"):
            validate_payload_width(
                b"A\x18B\x00",
                metrics=cg_metrics,
                max_pixels=224,
                source_name="cg-auto-correlated-pair-masking",
                renderer=TextRenderer.CG,
                cg_auto_size=True,
                choice_pair_widths=((67, 67), (74, 74)),
            )

        # 4f. Logical box width vs visible viewport / tighter registry policy cap:
        #     Choice labels 26px + 26px have unclamped right=86px (compact min=60px <= 80px).
        #     - A genuinely fixed on-screen 80px CG box (logical=80px, viewport=80px) shifts
        #       labels in StartYesNoChoiceWithLimit to x=10 and x=54 (ending at 80px with
        #       18px hand clearance) -> ADMITTED, while CG_MEASURE stays unbounded (86px).
        #     - A screen-clipped fixed 160px CG box with an 80px visible viewport
        #       (logical=160px, viewport=80px), a fixed 80px CG box under a 76px policy cap,
        #       an unknown-logical-width 80px CG viewport, a tight 80px BOX cap, and a tight
        #       80px paired TALK cap MUST all be REJECTED because C clamps only to the
        #       logical box/buffer width, never to a clipped viewport or tighter policy cap.
        from dataclasses import replace as dc_replace

        lbl_26 = b"AAAii\x00"  # 3*6 + 2*4 = 26px -> unclamped 16 + 44 + 26 = 86px
        _, fixed_80_report = apply_width_contract(
            repo_root=ROOT,
            locale="en",
            target_payloads=(b"A\x18\x00", lbl_26, lbl_26),
            registry=reg,
            compiled_models={},
            compiled_direct_system={},
            compiled_direct_talk={},
            compiled_choice_pairs=(),
            compiled_cg_choice_pairs=((1, 2),),
            compiled_box_choice_pairs=(),
            compiled_direct_box={},
            compiled_direct_helpbox={},
            compiled_direct_cg={0: ("fixed on-screen CG box 80px",)},
            compiled_direct_cg_widths={0: 80},
            compiled_direct_cg_box_widths={0: 80},
            compiled_direct_cg_auto_size=(),
            compiled_direct_subtitle={},
            compiled_ending_targets=(),
            fixed_label_ids=(),
            description_target_ids=(),
            character_name_targets=(),
            item_name_targets=(),
            font_metrics=compact_fonts,
            rewrite=False,
            native_english=False,
        )
        fixed_80_reqs = {
            req["renderer"]: req["max_line_width"]
            for req in fixed_80_report["records"][0]["requirements"]
        }
        self.assertEqual(fixed_80_reqs[TextRenderer.CG.value], 80)
        self.assertEqual(fixed_80_reqs[TextRenderer.CG_MEASURE.value], 86)

        with self.assertRaisesRegex(TextWidthContractError, r"86px.*80px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"A\x18\x00", lbl_26, lbl_26),
                registry=reg,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_choice_pairs=(),
                compiled_cg_choice_pairs=((1, 2),),
                compiled_box_choice_pairs=(),
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={0: ("screen-clipped fixed CG box 160px->80px",)},
                compiled_direct_cg_widths={0: 80},
                compiled_direct_cg_box_widths={0: 160},
                compiled_direct_cg_auto_size=(),
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=compact_fonts,
                rewrite=False,
                native_english=False,
            )
        with self.assertRaisesRegex(TextWidthContractError, r"86px.*80px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"A\x18\x00", lbl_26, lbl_26),
                registry=reg,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_choice_pairs=(),
                compiled_cg_choice_pairs=((1, 2),),
                compiled_box_choice_pairs=(),
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={0: ("unknown-logical-width CG viewport 80px",)},
                compiled_direct_cg_widths={0: 80},
                compiled_direct_cg_auto_size=(),
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=compact_fonts,
                rewrite=False,
                native_english=False,
            )
        tight_contexts = dict(reg.contexts)
        tight_contexts[reg.cg_context] = dc_replace(
            reg.contexts[reg.cg_context], max_pixels=76
        )
        tight_contexts[reg.box_context] = dc_replace(
            reg.contexts[reg.box_context], max_pixels=80
        )
        tight_contexts[reg.talk_context] = dc_replace(
            reg.contexts[reg.talk_context], max_pixels=80
        )
        tight_reg = dc_replace(reg, contexts=tight_contexts)
        with self.assertRaisesRegex(TextWidthContractError, r"80px.*76px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"A\x18\x00", lbl_26, lbl_26),
                registry=tight_reg,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_choice_pairs=(),
                compiled_cg_choice_pairs=((1, 2),),
                compiled_box_choice_pairs=(),
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={0: ("fixed CG 80px under 76px policy cap",)},
                compiled_direct_cg_widths={},
                compiled_direct_cg_box_widths={0: 80},
                compiled_direct_cg_auto_size=(),
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=compact_fonts,
                rewrite=False,
                native_english=False,
            )
        with self.assertRaisesRegex(TextWidthContractError, r"80px.*76px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"A\x18\x00", lbl_26, lbl_26),
                registry=reg,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_choice_pairs=(),
                compiled_cg_choice_pairs=((1, 2),),
                compiled_box_choice_pairs=(),
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={0: ("fixed CG 80px scrolled to 76px viewport",)},
                compiled_direct_cg_widths={0: 76},
                compiled_direct_cg_box_widths={0: 80},
                compiled_direct_cg_auto_size=(),
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=compact_fonts,
                rewrite=False,
                native_english=False,
            )
        with self.assertRaisesRegex(TextWidthContractError, r"86px.*80px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"A\x18\x00", lbl_26, lbl_26),
                registry=tight_reg,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_choice_pairs=(),
                compiled_cg_choice_pairs=(),
                compiled_box_choice_pairs=((1, 2),),
                compiled_direct_box={0: ("tight BOX cap 80px",)},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=compact_fonts,
                rewrite=False,
                native_english=False,
            )
        with self.assertRaisesRegex(TextWidthContractError, r"86px.*80px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00", lbl_26, lbl_26),
                registry=tight_reg,
                compiled_models={},
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_choice_pairs=((1, 2),),
                compiled_talk_yes_no_choice_pairs=((1, 2),),
                compiled_talk_buy_sell_choice_pairs=(),
                compiled_cg_choice_pairs=(),
                compiled_box_choice_pairs=(),
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_subtitle={},
                compiled_ending_targets=(),
                fixed_label_ids=(),
                description_target_ids=(),
                character_name_targets=(),
                item_name_targets=(),
                font_metrics=compact_fonts,
                rewrite=False,
                native_english=False,
            )

        # 5. [A] continuation: GetCgTextBoxDimensions resets w=0 after [A] (+8), sizing box to 48px,
        #    while CgText continues drawing on the same row (6 + 48 = 54px > 48px) -> REJECTED!
        with self.assertRaisesRegex(TextWidthContractError, r"54px.*48px"):
            validate_payload_width(
                b"A\x03" + b"B" * 8 + b"\x00",
                metrics=cg_metrics,
                max_pixels=224,
                source_name="cg-auto-a-continuation-clip",
                renderer=TextRenderer.CG,
                cg_auto_size=True,
            )

    def test_review_6387572631_cg_heights_0_and_1_reject_visible_text_while_height_2_admits(self):
        """PR #531 Review 6387572631 finding 4959245564: fixed CG heights 0 and 1 have
        displayed_rows == boxHeight // 2 == 0 in CgText_Display (src/cgtext.c:1094),
        so ordinary visible text MUST be rejected while height 2 (displayed_rows == 1) admits it."""
        ascii_w = {c: 8 for c in range(0x20, 0x7F)}
        cg_metrics = WidthMetrics("en", "talk", ascii_w, {}, native_english=True)
        line_160px = b"A" * 20 + b"\x00"  # 20 * 8px = 160px

        for bad_h in (0, 1):
            with self.subTest(cg_box_height=bad_h):
                with self.assertRaisesRegex(
                    TextWidthContractError,
                    rf"CG boxHeight={bad_h} displays 0 full rows",
                ):
                    validate_payload_width(
                        line_160px,
                        metrics=cg_metrics,
                        max_pixels=160,
                        source_name=f"cg-h{bad_h}-visible-rejected",
                        renderer=TextRenderer.CG,
                        cg_box_height=bad_h,
                    )
        # Positive control: height 2 displays 1 full row (0..0), admitting the 160px line!
        stats = validate_payload_width(
            line_160px,
            metrics=cg_metrics,
            max_pixels=160,
            source_name="cg-h2-visible-ok",
            renderer=TextRenderer.CG,
            cg_box_height=2,
        )
        self.assertEqual(stats["max_line_width"], 160)

    def test_review_b17cfce7b_right_aligned_auto_cg_measured_tile_visibility_and_text_system_default(
        self,
    ):
        """PR #531 Review findings 4960207706 & 4960207819:
        1. Right-aligned auto-sized CG box at x=31 with BG_1.x=0xFFFC renders a 220px line
           at [20, 240) (valid) while rejecting a 224px line ([20, 244)) and a 216px line
           ([28, 244)), using the measured tile-rounded box width rather than a 4px remainder.
        2. Overriding system_default_240.style to 'talk' in the width registry must never
           substitute Talk metrics for compiler-proven System Text draws, while explicit
           Talk-font Text requirements continue to use Talk metrics."""
        from scripts.localization.game_locales.width_contract import (
            DEFAULT_WIDTH_REGISTRY_PATH,
            WidthContext,
            WidthRegistry,
            apply_width_contract,
        )

        # 1. Right-aligned auto-sized CG visibility at x=31, bg_off_x=0xFFFC (right_x=244):
        ascii_4px = {c: 4 for c in range(0x20, 0x7F)}
        cg_metrics = WidthMetrics("en", "talk", ascii_4px, {}, native_english=True)
        anchor = ((31, 0xFFFC),)
        # 220px = 55 * 4px -> boxWidth = ceil(220/8) = 28 (224px), screen_x = 20, [20, 240) -> VALID!
        ok_220 = validate_payload_width(
            b"A" * 55 + b"\x00",
            metrics=cg_metrics,
            max_pixels=220,
            source_name="cg-right-auto-220-ok",
            renderer=TextRenderer.CG,
            cg_auto_size=True,
            cg_auto_right_anchors=anchor,
        )
        self.assertEqual(ok_220["max_line_width"], 220)
        # 224px = 56 * 4px -> boxWidth = 28, screen_x = 20, [20, 244) -> OVERFLOW REJECTED!
        with self.assertRaisesRegex(TextWidthContractError, r"224px.*220px"):
            validate_payload_width(
                b"A" * 56 + b"\x00",
                metrics=cg_metrics,
                max_pixels=224,
                source_name="cg-right-auto-224-overflow",
                renderer=TextRenderer.CG,
                cg_auto_size=True,
                cg_auto_right_anchors=anchor,
            )
        # 216px = 54 * 4px -> boxWidth = 27 (216px), screen_x = 28, [28, 244) -> OVERFLOW REJECTED!
        with self.assertRaisesRegex(TextWidthContractError, r"216px.*212px"):
            validate_payload_width(
                b"A" * 54 + b"\x00",
                metrics=cg_metrics,
                max_pixels=220,
                source_name="cg-right-auto-216-overflow",
                renderer=TextRenderer.CG,
                cg_auto_size=True,
                cg_auto_right_anchors=anchor,
            )
        # 4px valid ([236, 240)), 8px rejected ([236, 244))
        ok_4 = validate_payload_width(
            b"A\x00",
            metrics=cg_metrics,
            max_pixels=220,
            source_name="cg-right-auto-4-ok",
            renderer=TextRenderer.CG,
            cg_auto_size=True,
            cg_auto_right_anchors=anchor,
        )
        self.assertEqual(ok_4["max_line_width"], 4)
        with self.assertRaisesRegex(TextWidthContractError, r"8px.*4px"):
            validate_payload_width(
                b"AA\x00",
                metrics=cg_metrics,
                max_pixels=220,
                source_name="cg-right-auto-8-overflow",
                renderer=TextRenderer.CG,
                cg_auto_size=True,
                cg_auto_right_anchors=anchor,
            )

        # 2. Registry overriding system_default_240.style = "talk":
        #    10 chars with System advance=10px (100px > 64px) and Talk advance=6px (60px <= 64px).
        base_reg = load_width_registry(ROOT / DEFAULT_WIDTH_REGISTRY_PATH)
        mut_contexts = dict(base_reg.contexts)
        orig_def = mut_contexts[base_reg.default_context]
        mut_contexts[base_reg.default_context] = WidthContext(
            name=orig_def.name,
            style="talk",
            max_pixels=orig_def.max_pixels,
            allow_generated_wrap=orig_def.allow_generated_wrap,
            source=orig_def.source,
        )
        overridden_reg = WidthRegistry(
            path=base_reg.path,
            contexts=mut_contexts,
            default_context=base_reg.default_context,
            ending_context=base_reg.ending_context,
            fixed_context=base_reg.fixed_context,
            subtitle_context=base_reg.subtitle_context,
            talk_context=base_reg.talk_context,
            box_context=base_reg.box_context,
            cg_context=base_reg.cg_context,
            schema_sha256=base_reg.schema_sha256,
        )
        synth_fonts = {
            "ascii": {
                "system": {c: 10 for c in range(0x20, 0x7F)},
                "talk": {c: 6 for c in range(0x20, 0x7F)},
            },
            "localized": {},
            "inputs": {"source": "test"},
        }
        ten_chars = b"A" * 10 + b"\x00"  # 100px System, 60px Talk
        # Compiler-proven System Text draw into 64px InitText MUST fail closed (100px > 64px)!
        with self.assertRaisesRegex(TextWidthContractError, r"0x0001.*100px.*64px"):
            apply_width_contract(
                repo_root=ROOT,
                locale="en",
                target_payloads=(b"\x00", ten_chars),
                fallback_payloads=(b"\x00", ten_chars),
                registry=overridden_reg,
                compiled_models={},
                compiled_direct_system={1: ("InitText(..., 8) System draw",)},
                compiled_direct_system_widths={1: 64},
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
                font_metrics=synth_fonts,
                rewrite=False,
                native_english=False,
            )
        # Explicit Talk-font Text draw (SetTextFontGlyphs(1)) into 64px MUST still pass (60px <= 64px)!
        _, talk_val = apply_width_contract(
            repo_root=ROOT,
            locale="en",
            target_payloads=(b"\x00", ten_chars),
            fallback_payloads=(b"\x00", ten_chars),
            registry=overridden_reg,
            compiled_models={},
            compiled_direct_system={},
            compiled_direct_talk={},
            compiled_direct_talk_single_line={1: ("SetTextFontGlyphs(1) Talk Text draw",)},
            compiled_direct_talk_single_line_widths={1: 64},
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
            font_metrics=synth_fonts,
            rewrite=False,
            native_english=False,
        )
        self.assertEqual(talk_val["records"][1]["requirements"][0]["style"], "talk")
        self.assertEqual(talk_val["records"][1]["requirements"][0]["max_line_width"], 60)

    def test_review_6389674954_auto_cg_validates_correlated_cross_locale_tact_substitution_states(
        self,
    ):
        """PR #531 Review 6389674954 finding 4960935509: auto-sized CG boxes must validate
        every supported correlated `(CG_MEASURE width, CG draw width)` substitution state
        against its own measured-and-rounded box width, rejecting cross-locale [Tact]
        replacements (e.g., English selected with Japanese enabled) that draw wider than
        GetCgTextBoxDimensions measures, even when both empty and independent-max states fit."""
        from scripts.localization.game_locales.width_contract import (
            compute_substitution_bounds,
        )

        # Shared-UTF-8 English (native_english=False) with Japanese enabled:
        # ASCII glyphs 6px each; 3-byte Japanese 'あ' (0xE3 0x81 0x82) measures byte 0 only (6px)
        # in GetCgTextBoxDimensions (CG_MEASURE) while drawing all 3 bytes (18px) in CG!
        # Over TACTICIAN_NAME_MAX_BYTES=10:
        #   - 10 ASCII chars -> (meas=60, draw=60)
        #   - 3 Japanese chars (9 bytes) -> (meas=18, draw=54)
        #   - 3 Japanese chars + 1 ASCII (10 bytes) -> (meas=24, draw=60)
        ascii_w = {c: 6 for c in range(0x20, 0x100)}
        en_utf8_metrics = WidthMetrics("en", "talk", ascii_w, {}, native_english=False)
        bounds_en_ja = compute_substitution_bounds(
            ROOT,
            metrics=en_utf8_metrics,
            renderer=TextRenderer.CG,
            enabled_locales=("en", "ja"),
            compiled_tactician_grids={"ja": (("sTacticianGridJa", "あ"),)},
        )
        # Correlated Japanese [Tact] state (18, 54) and (24, 60) must be captured alongside (60, 60)!
        self.assertIn((18, 54), bounds_en_ja.cg_tact_states)
        self.assertIn((24, 60), bounds_en_ja.cg_tact_states)
        self.assertIn((60, 60), bounds_en_ja.cg_tact_states)

        # Single-line auto-sized CG "Hi [Tact]" (prefix 18px):
        # - empty (0, 0): meas=18 -> box=24, draw=18 <= 24 (passes)
        # - independent max (60, 60): meas=78 -> box=80, draw=78 <= 80 (passes)
        # - 1-char Japanese [Tact] (6, 18): meas=24 -> box=24, draw=36 > 24 -> MUST REJECT!
        hi_tact = b"Hi \x80\x20\x00"
        with self.assertRaisesRegex(TextWidthContractError, r"36px.*24px"):
            validate_payload_width(
                hi_tact,
                metrics=en_utf8_metrics,
                max_pixels=224,
                source_name="cg-auto-en-ja-tact-clip",
                renderer=TextRenderer.CG,
                substitution_bounds=bounds_en_ja,
                cg_auto_size=True,
            )

        # Positive control 1: English-only build has no CJK [Tact] divergence -> ADMITTED!
        bounds_en_only = compute_substitution_bounds(
            ROOT,
            metrics=en_utf8_metrics,
            renderer=TextRenderer.CG,
            enabled_locales=("en",),
        )
        validate_payload_width(
            hi_tact,
            metrics=en_utf8_metrics,
            max_pixels=224,
            source_name="cg-auto-en-only-tact-ok",
            renderer=TextRenderer.CG,
            substitution_bounds=bounds_en_only,
            cg_auto_size=True,
        )

        # Positive control 2: Multi-line auto-sized CG whose first line already widens the
        # measured box to >= 80px (14 * 6px = 84px -> box=88px >= max draw 78px) -> ADMITTED,
        # while a narrower first line (10 * 6px = 60px -> box=64px < 72px) -> REJECTED!
        validate_payload_width(
            b"A" * 14 + b"\x01Hi \x80\x20\x00",
            metrics=en_utf8_metrics,
            max_pixels=224,
            source_name="cg-auto-en-ja-wide-line1-ok",
            renderer=TextRenderer.CG,
            substitution_bounds=bounds_en_ja,
            cg_auto_size=True,
        )
        with self.assertRaisesRegex(TextWidthContractError, r"72px.*64px"):
            validate_payload_width(
                b"A" * 10 + b"\x01Hi \x80\x20\x00",
                metrics=en_utf8_metrics,
                max_pixels=224,
                source_name="cg-auto-en-ja-narrow-line1-clip",
                renderer=TextRenderer.CG,
                substitution_bounds=bounds_en_ja,
                cg_auto_size=True,
            )


if __name__ == "__main__":
    unittest.main()
