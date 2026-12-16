"""Focused positive and negative tests for #374 selected text admission."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools/gba-playtest/tests"))

from host_mode import host_only_enabled  # noqa: E402
from scripts.localization.game_catalog.build import (  # noqa: E402
    GameCatalogError,
    admit_english_catalog,
    build_game_catalog,
)
from scripts.localization.game_catalog.compiled_inputs import (  # noqa: E402
    CompiledInputError,
    validate_compiled_references,
    write_unit_observation,
)
from scripts.localization.game_catalog.control_streams import (  # noqa: E402
    ControlStreamError,
    ENGLISH_STORAGE_BYTES,
    validate_final_payload_storage,
)


def _arm_compiler() -> str | None:
    return shutil.which(os.environ.get("MODERN_CC", "arm-none-eabi-gcc"))


def _write_minimal_english_set(directory: Path, *, count: int = 3) -> dict[str, Path]:
    defs = directory / "textdefs.txt"
    defs.write_text(
        "[X] = 0\n"
        "[LF] = 1\n"
        "[A] = 3\n"
        "[OpenLeft] = 0x08\n"
        "[LoadFace] = 0x10\n"
        "[FID_Eirika] = 0x02, 0x01\n"
        "[BreakTalk] = 0x80, 0x04\n"
        "[Tact] = 0x80, 0x20\n"
        "[Item] = 0x80, 0x22\n",
        encoding="utf-8",
    )
    texts = directory / "texts.txt"
    header = directory / "msg.h"
    text_lines = [
        "#0x0\nZero[X]\n",
        "## MSG_ONE\n[OpenLeft][LoadFace][FID_Eirika]First[BreakTalk]Second[A][X]\n",
    ]
    header_lines = [
        "#ifndef MSG_H\n#define MSG_H\n",
        "#define MSG_000 0x0000\n",
        "#define MSG_ONE 0x0001\n",
    ]
    for idx in range(2, count):
        name = f"MSG_{idx:03X}"
        text_lines.append(f"## {name}\nEntry {idx}[X]\n")
        header_lines.append(f"#define {name} 0x{idx:04X}\n")
    header_lines.append(f"#define MSG_COUNT 0x{count:04X}\n#endif\n")
    texts.write_text("".join(text_lines), encoding="utf-8")
    header.write_text("".join(header_lines), encoding="utf-8")
    return {"texts": texts, "defs": defs, "header": header}


def _unit_dict(
    compiler: str,
    *,
    logical_source: str,
    source_path: Path,
    object_path: Path,
    extra_flags: tuple[str, ...] = (),
) -> dict:
    return {
        "logical_source": logical_source,
        "selected_source": str(source_path),
        "compiler_input": str(source_path),
        "object": str(object_path),
        "preprocessor_argv": [],
        "compiler_argv": [
            compiler,
            "-mcpu=arm7tdmi",
            "-mthumb",
            "-std=gnu11",
            "-fgnu89-inline",
            "-DMODERN=1",
            "-I" + str(ROOT / "include"),
            "-I" + str(ROOT),
            *extra_flags,
            "-c",
            str(source_path),
            "-o",
            str(object_path),
        ],
    }


def _write_context(path: Path, units: list[dict]) -> Path:
    path.write_text(
        json.dumps({
            "schema_version": 1,
            "kind": "fe8-selected-text-inputs",
            "source_root": str(ROOT),
            "linker": "arm-none-eabi-ld",
            "units": units,
        }),
        encoding="utf-8",
    )
    return path


def _wrapped_ascii(ch: str, total: int) -> str:
    out = []
    rem = total
    while rem > 0:
        if rem <= 24:
            out.append(ch * rem)
            rem = 0
        else:
            out.append(ch * 23 + "[NL]")
            rem -= 24
    return "".join(out)


class SelectedTextAdmissionHostTests(unittest.TestCase):
    def test_selected_header_rejects_retired_rebound_conditional_and_unowned_allocations(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            files = _write_minimal_english_set(work, count=3)
            original = files["header"].read_text(encoding="utf-8")

            report = admit_english_catalog(
                english_texts_path=files["texts"],
                english_definitions_path=files["defs"],
                target_header_path=files["header"],
                event_root_path=work,
            )
            self.assertEqual(report["target_count"], 3)

            adverse_headers = (
                original.replace("#define MSG_ONE 0x0001", "#define MSG_ONE 0x0002"),
                original + "#define MSG_RETIRED 0xFFFF\n",
                original + "#define MSG_RETIRED 0xFFFFu\n",
                original + "#define MSG_RETIRED (1u + 2u)\n",
                original + "#define RETIRED_ALIAS -1\n",
                original + "#define RETIRED_ALIAS (1u + 2u)\n",
                original + "#define RETIRED_ALIAS MSG_ONE\n",
                original + "#undef MSG_ONE\n#define MSG_ONE (0x0001)\n",
                original + "#define MSG_ONE (0x0001)\n",
                original.replace(
                    "#define MSG_ONE 0x0001",
                    "#if 0\n#define MSG_ONE 0x0001\n#endif",
                ),
                original.replace(
                    "#define MSG_ONE 0x0001",
                    "#i\\\nf 0\n#define MSG_ONE 0x0001\n#endif",
                ),
                original.replace(
                    "#define MSG_ONE 0x0001",
                    "%:if 0\n#define MSG_ONE 0x0001\n%:endif",
                ),
                original.replace(
                    "#define MSG_COUNT ",
                    "// continued comment\\\n#define MSG_COUNT ",
                ),
                "\n".join(
                    "/* " + line + " */" if line.startswith("#define MSG_COUNT ") else line
                    for line in original.splitlines()
                ) + "\n",
                original + '#include "external-allocations.h"\n',
            )
            for bad_header in adverse_headers:
                with self.subTest(bad_header=bad_header[:80]):
                    files["header"].write_text(bad_header, encoding="utf-8")
                    with self.assertRaises((GameCatalogError, ValueError)):
                        admit_english_catalog(
                            english_texts_path=files["texts"],
                            english_definitions_path=files["defs"],
                            target_header_path=files["header"],
                            event_root_path=work,
                        )

            benign = (
                original.replace("MSG_H", "MSG_PROJECT_CUSTOM_H").replace(
                    "#define MSG_ONE 0x0001",
                    "#defi\\\nne MSG_ONE ((0x0001u)) /* comment */",
                ).replace(
                    "#define MSG_002 0x0002",
                    "%:define MSG_002 02UL",
                )
                + "/*\n#if 0\n#define MSG_COMMENTED_RETIRED 0xFFFF\n#endif\n*/\n"
            )
            files["header"].write_text(benign, encoding="utf-8")
            self.assertEqual(
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    event_root_path=work,
                )["target_count"],
                3,
            )

    def test_reusable_final_payload_storage_validator_enforces_raw_substitution_and_post_transform_bounds(self):
        # Exact EN/qps raw limit 0x1000 passes; 0x1001 fails.
        exact_en = b"A" * (ENGLISH_STORAGE_BYTES - 1) + b"\x00"
        over_en = b"A" * ENGLISH_STORAGE_BYTES + b"\x00"
        self.assertEqual(
            validate_final_payload_storage(
                exact_en,
                source_name="exact-en",
                max_storage_bytes=ENGLISH_STORAGE_BYTES,
                english_native_buffers=True,
            )["payload_bytes"],
            ENGLISH_STORAGE_BYTES,
        )
        with self.assertRaisesRegex(ControlStreamError, "storage bound"):
            validate_final_payload_storage(
                over_en,
                source_name="over-en",
                max_storage_bytes=ENGLISH_STORAGE_BYTES,
                english_native_buffers=True,
            )

        # Post-transform wrapping overflow: fits before newline insertion, overflows after.
        pre_wrap = b"A" * 30 + b"\x00"
        post_wrap = b"A" * 15 + b"\x01" + b"A" * 15 + b"\x00"
        validate_final_payload_storage(
            pre_wrap, source_name="pre-wrap", max_storage_bytes=31,
        )
        with self.assertRaisesRegex(ControlStreamError, "storage bound"):
            validate_final_payload_storage(
                post_wrap, source_name="post-wrap", max_storage_bytes=31,
            )

        # EN/qps substitution overflow (Tact buffer 0x100 for StrInsertTact consumers,
        # normal dialogue [Tact] fits 0x1000 cache directly, and Special buffer 0x356).
        tact_ok = b"A" * 20 + b"\x80\x20\x00"
        tact_over = b"A" * 250 + b"\x80\x20\x00"
        validate_final_payload_storage(
            tact_ok,
            source_name="tact-ok",
            max_storage_bytes=ENGLISH_STORAGE_BYTES,
            english_native_buffers=True,
            force_tact_transform=True,
        )
        # Ordinary dialogue with [Tact] (> 256 B) passes without StrInsertTact limit.
        validate_final_payload_storage(
            tact_over,
            source_name="tact-dialogue-ok",
            max_storage_bytes=ENGLISH_STORAGE_BYTES,
            english_native_buffers=True,
        )
        with self.assertRaisesRegex(ControlStreamError, "transform"):
            validate_final_payload_storage(
                tact_over,
                source_name="tact-over",
                max_storage_bytes=ENGLISH_STORAGE_BYTES,
                english_native_buffers=True,
                force_tact_transform=True,
            )

        item_over_en = b"\x80\x22" * 4 + b"\x00"
        with self.assertRaisesRegex(ControlStreamError, "transform"):
            validate_final_payload_storage(
                item_over_en,
                source_name="item-over-en",
                max_storage_bytes=ENGLISH_STORAGE_BYTES,
                english_native_buffers=True,
            )

        # CJK transform buffer 0x400: 2 items pass, 5 items overflow.
        validate_final_payload_storage(
            b"\x80\x22" * 2 + b"\x00",
            source_name="cjk-item-ok",
            max_storage_bytes=0x1600,
            english_native_buffers=False,
        )
        with self.assertRaisesRegex(ControlStreamError, "transform"):
            validate_final_payload_storage(
                b"\x80\x22" * 5 + b"\x00",
                source_name="cjk-item-over",
                max_storage_bytes=0x1600,
                english_native_buffers=False,
            )

        # Malformed/truncated controls and embedded/missing NUL fail without deleting bytes.
        for bad in (b"abc", b"a\x00b\x00", b"\x10\x01\x00", b"\x80\x00", b"\x80\x01\x00"):
            with self.subTest(bad=bad):
                with self.assertRaises(ControlStreamError):
                    validate_final_payload_storage(
                        bad,
                        source_name="malformed",
                        max_storage_bytes=ENGLISH_STORAGE_BYTES,
                    )

    def test_admit_english_cli_preserves_previous_publication_on_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            files = _write_minimal_english_set(work, count=3)
            output = work / "admission.json"
            cmd = [
                sys.executable, "-B", "-m", "scripts.localization.game_catalog",
                "admit-english",
                "--english-texts", str(files["texts"]),
                "--english-definitions", str(files["defs"]),
                "--target-header", str(files["header"]),
                "--event-root", str(work),
                "--output", str(output),
            ]
            ok = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            prior_bytes = output.read_bytes()

            # Mutate with an unknown control token -> must fail and preserve prior output bytes.
            original_texts = files["texts"].read_text(encoding="utf-8")
            files["texts"].write_text(
                original_texts.replace("Zero[X]", "Zero[UnknownCtrl][X]"),
                encoding="utf-8",
            )
            bad = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(bad.returncode, 0)
            self.assertEqual(output.read_bytes(), prior_bytes)

            # Mutate with an oversized >4096B English message -> must fail and preserve prior output bytes.
            files["texts"].write_text(
                original_texts.replace("Zero[X]", "Z" * 4096 + "[X]"),
                encoding="utf-8",
            )
            bad2 = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(bad2.returncode, 0)
            self.assertIn("storage bound", bad2.stderr)
            self.assertEqual(output.read_bytes(), prior_bytes)

    def test_english_definitions_match_native_textprocess_and_reject_block_comment_drift(self):
        from scripts.localization.game_catalog.english_source import load_english_definitions
        from scripts.texttools import textprocess

        # Positive control: committed vanilla texts/textdefs.txt matches textprocess.load_control_chars exactly.
        vanilla_defs = ROOT / "texts/textdefs.txt"
        self.assertEqual(
            load_english_definitions(vanilla_defs),
            textprocess.load_control_chars(vanilla_defs),
        )

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            files = _write_minimal_english_set(work, count=3)
            base_defs = files["defs"].read_text(encoding="utf-8")
            files["texts"].write_text(
                "#0x0\n[Probe][X]\n## MSG_ONE\nOne[X]\n## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )

            # (a) Exact 4932541914 regression: `[Probe] = 0x41` followed by a multiline block-commented
            #     `[Probe] = 0x80, 0xFF` causes textprocess.load_control_chars to emit 80 FF 00;
            #     admission MUST reject it instead of stripping the block comment and validating 41 00!
            files["defs"].write_text(
                base_defs
                + "[Probe] = 0x41\n"
                + "/*\n"
                + "[Probe] = 0x80, 0xFF\n"
                + "*/\n",
                encoding="utf-8",
            )
            self.assertEqual(
                textprocess.load_control_chars(files["defs"])["Probe"],
                (0x80, 0xFF),
            )
            with self.assertRaisesRegex(GameCatalogError, "duplicate text definition"):
                load_english_definitions(files["defs"])
            with self.assertRaisesRegex(GameCatalogError, "duplicate text definition"):
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    event_root_path=work,
                )

            # (b) Block-commented unsupported control with NO prior [Probe] definition:
            #     load_english_definitions agrees with textprocess ((0x80, 0xFF)), so
            #     admission rejects the unsupported control stream 80 FF 00!
            files["defs"].write_text(
                base_defs
                + "/*\n"
                + "[Probe] = 0x80, 0xFF\n"
                + "*/\n",
                encoding="utf-8",
            )
            self.assertEqual(
                load_english_definitions(files["defs"])["Probe"],
                (0x80, 0xFF),
            )
            with self.assertRaisesRegex(GameCatalogError, "unsupported"):
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    event_root_path=work,
                )

            # (c) Trailing inline comments (which textprocess rejects with ValueError) and
            #     non-canonical spacing (`[Probe]=0x41`, which textprocess ignores) MUST fail closed!
            for bad_line in (
                "[Probe] = 0x41 /* trailing comment */\n",
                "[Probe] = 0x41 // trailing comment\n",
                "[Probe]=0x41\n",
                "[A] [Probe] = 0x41\n",
            ):
                with self.subTest(bad_line=bad_line.strip()):
                    files["defs"].write_text(base_defs + bad_line, encoding="utf-8")
                    with self.assertRaises(GameCatalogError):
                        load_english_definitions(files["defs"])

            # (d) Positive control: valid [Probe] = 0x41 with line comments and single-line
            #     non-matching `/* [Probe] = 0x80, 0xFF */` matches textprocess.load_control_chars
            #     (both resolve Probe=(0x41,)) and passes admission cleanly!
            files["defs"].write_text(
                base_defs
                + "// valid comment\n"
                + "# another comment\n"
                + "[Probe] = 0x41\n"
                + "/* [Probe] = 0x80, 0xFF */\n",
                encoding="utf-8",
            )
            self.assertEqual(
                load_english_definitions(files["defs"]),
                textprocess.load_control_chars(files["defs"]),
            )
            self.assertEqual(load_english_definitions(files["defs"])["Probe"], (0x41,))
            admit_english_catalog(
                english_texts_path=files["texts"],
                english_definitions_path=files["defs"],
                target_header_path=files["header"],
                event_root_path=work,
            )


@unittest.skipIf(host_only_enabled(), "explicit host-only lane excludes ARM compiler checks")
class SelectedTextAdmissionNativeTests(unittest.TestCase):
    def setUp(self):
        self.compiler = _arm_compiler()
        if self.compiler is None:
            self.skipTest("selected ARM compiler is unavailable")

    def test_compiled_references_validate_constants_nested_positional_fields_tables_and_excludes_non_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = work / "unit.c"
            obj = work / "unit.o"
            ctx = _write_context(
                work / "ctx.json",
                [_unit_dict(self.compiler, logical_source="src/unit.c", source_path=source, object_path=obj)],
            )

            # Complete constant expressions across calls and struct fields.
            forms = (
                ("void F(void) {{ GetStringFromIndex({value}); }}", False),
                ("void F(void) {{ StartTalkMsg(1, 1, {value}); }}", False),
                ("void F(void) {{ StartTalkMsgExt(1, 1, {value}, 0); }}", False),
                ("const struct ItemData R = {{.nameTextId = {value}}};", True),
                ("const struct ItemData R = {{.descTextId = {value}}};", True),
                ("const struct ItemData R = {{.useDescTextId = {value}}};", True),
                ("const struct ItemData R[] = {{[0].nameTextId = {value}}};", True),
            )
            for form, narrow_u16 in forms:
                for value, valid in (
                    ("(1u)", True),
                    ("3u - 2u", True),
                    ("(u16)65536u", True),
                    ("(u16)(65535u + 2u)", True),
                    ("sizeof(u16)", True),
                    (r"'\1'", True),
                    ("65537u", narrow_u16),
                    ("4294967297ULL", True),
                    ("(1u + 2u)", False),
                    ("-1", False),
                    ("(u16)-1", False),
                    ("sizeof(u32)", False),
                    ("'3'", False),
                ):
                    with self.subTest(form=form, value=value):
                        source.write_text(
                            '#include "global.h"\n#include "bmitem.h"\n#include "scene.h"\n'
                            + form.format(value=value) + "\n",
                            encoding="ascii",
                        )
                        if valid:
                            validate_compiled_references(ctx, target_count=3)
                        else:
                            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                                validate_compiled_references(ctx, target_count=3)

            # Non-ID fields, ExpansionMsgId typedef, nested/positional fields, local structs, and ID tables.
            cases = (
                ('struct P { const char *msg; }; const struct P p = {.msg = "text"};', True),
                ("struct P { int *msg[2]; }; const struct P p = {.msg = {0, 0}};", True),
                ("struct P { struct { int a, b; } msg; }; const struct P p = {.msg = {3, 4}};", True),
                ('#include "expansion_locale.h"\nstruct E { ExpansionMsgId msg; }; const struct E e = {.msg = 99};', True),
                ("struct Inner { u16 msgId; }; struct Outer { struct Inner in[2]; }; const struct Outer o = {{{1}, {2}}};", True),
                ("struct Inner { u16 msgId; }; struct Outer { struct Inner in[2]; }; const struct Outer o = {{{1}, {3}}};", False),
                ('#include "uimenu.h"\nconst struct MenuItemDef m = {0, 0, 3, 0, 0, 0, 0, 0};', False),
                ('#include "bmguide.h"\nconst struct GuideEnt g = {.details = 3};', False),
                ("const u16 gIds[] = {1, 3}; void F(int i) { GetStringFromIndex(gIds[i]); }", False),
                ('#include "uimenu.h"\nvoid F(void) { struct MenuItemDef m = {0, 0, 3, 0, 0, 0, 0, 0}; (void)m; }', False),
                ("struct Inner { u16 msgId; }; struct Outer { struct Inner in[2]; }; void F(void) { struct Outer o = {{{1}, {3}}}; (void)o; }", False),
                ('#include "scene.h"\nvoid F(void) { GetStringFromIndex((StartTalkMsg(1, 1, 3), 1)); }', False),
                ("void F(void) { enum { M = 3 }; GetStringFromIndex(__builtin_bswap16(M << 8)); }", False),
                ("#if __INCLUDE_LEVEL__ == 0\ntypedef u16 Mid;\n#else\ntypedef u8 Mid;\n#endif\nvoid F(void) { GetStringFromIndex((Mid)256u); }", False),
                ("#if __INCLUDE_LEVEL__ == 0\ntypedef u8 Mid;\n#else\ntypedef u16 Mid;\n#endif\nvoid F(void) { GetStringFromIndex((Mid)256u); }", True),
            )
            for body, valid in cases:
                with self.subTest(body=body[:70]):
                    source.write_text('#include "global.h"\n' + body + "\n", encoding="ascii")
                    if valid:
                        validate_compiled_references(ctx, target_count=3)
                    else:
                        with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                            validate_compiled_references(ctx, target_count=3)

    def test_shop_wrapper_offset_boundary_and_custom_offset_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            shop_src = work / "shop.c"
            ctx = _write_context(
                work / "ctx.json",
                [_unit_dict(self.compiler, logical_source="src/bmshop.c", source_path=shop_src, object_path=work / "shop.o")],
            )
            template = (
                '#include "global.h"\n#include "bmshop.h"\n'
                "int CONST_DATA gShopDialogueOffsetLut[] = {{ {offsets} }};\n"
                "void CallShop(struct ProcShop *p) {{ StartShopDialogue({base}, p); }}\n"
            )
            # With offsets {0, 1, 2} and target_count=10: base=7 -> 7,8,9 (ok); base=8 -> 8,9,10 (fail).
            shop_src.write_text(template.format(offsets="0, 1, 2", base=7), encoding="ascii")
            _, stats = validate_compiled_references(ctx, target_count=10)
            self.assertEqual(stats["shop_call_count"], 3)

            shop_src.write_text(template.format(offsets="0, 1, 2", base=8), encoding="ascii")
            with self.assertRaisesRegex(CompiledInputError, "offset 2"):
                validate_compiled_references(ctx, target_count=10)

            # With replaced offset table {0, 1, 2, 3}: base=7 now fails at offset 3 while base=6 passes.
            shop_src.write_text(template.format(offsets="0, 1, 2, 3", base=7), encoding="ascii")
            with self.assertRaisesRegex(CompiledInputError, "offset 3"):
                validate_compiled_references(ctx, target_count=10)

            shop_src.write_text(template.format(offsets="0, 1, 2, 3", base=6), encoding="ascii")
            _, stats2 = validate_compiled_references(ctx, target_count=10)
            self.assertEqual(stats2["shop_call_count"], 4)

    def test_active_included_vs_excluded_inactive_events_portraits_and_continuations(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            files = _write_minimal_english_set(work, count=3)
            ev_inc = work / "active_ev.h"
            ev_src = work / "events.c"
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/events_script.c",
                        source_path=ev_src,
                        object_path=work / "events.o",
                        extra_flags=("-I" + str(work), "-include", str(files["header"])),
                    )
                ],
            )

            # Excluded #if 0 invalid event must NOT fail; active included event with matching BreakTalk/TEXTCONT passes.
            ev_inc.write_text(
                "CONST_DATA EventScr ActiveEv[] = {\n"
                "    EvtTextStart\n"
                "    EvtTextShow(MSG_ONE)\n"
                "    EvtTextWaitLock\n"
                "    EvtContinueText\n"
                "    EvtTextWaitLock\n"
                "    EvtTextRemoveAll\n"
                "    EvtReturn\n"
                "};\n",
                encoding="ascii",
            )
            ev_src.write_text(
                '#include "global.h"\n#include "eventscript.h"\n'
                "#if 0\n"
                "CONST_DATA EventScr ExcludedInactive[] = { EvtTextShow(0x00FF) EvtReturn };\n"
                "#endif\n"
                '#include "active_ev.h"\n',
                encoding="ascii",
            )
            report = admit_english_catalog(
                english_texts_path=files["texts"],
                english_definitions_path=files["defs"],
                target_header_path=files["header"],
                compile_context_path=ctx,
            )
            self.assertEqual(report["reference_admission"]["event_message_count"], 1)
            self.assertEqual(report["control_stream"]["modeled_target_count"], 1)

            # Active dangling event ID, slot-2 indirect dangling ID, invalid portrait, invalid speaker slot,
            # and BreakTalk/TEXTCONT mismatch must all fail.
            bad_events = (
                ("EvtTextShow(0x0003)", "outside the active message set"),
                ("EvtSetSlot(2, 0x0003) EvtTextShow(0xFFFF)", "outside the active message set"),
                ("EvtDisplayPopupSilently(0x0003, 0, 0)", "outside the active message set"),
                ("WmEvtShowText(0x0003, 0)", "outside the active message set"),
                ("EvtDisplayFace(0, 0x01FE)", "not an active portrait"),
                ("EvtDisplayFace(9, 2)", "speaker slot"),
                ("EvtTextStart EvtTextShow(MSG_ONE) EvtTextRemoveAll", "BreakTalk"),
            )
            for body, pattern in bad_events:
                with self.subTest(body=body):
                    ev_inc.write_text(
                        f"CONST_DATA EventScr ActiveEv[] = {{ {body} EvtReturn }};\n",
                        encoding="ascii",
                    )
                    with self.assertRaisesRegex(GameCatalogError, pattern):
                        admit_english_catalog(
                            english_texts_path=files["texts"],
                            english_definitions_path=files["defs"],
                            target_header_path=files["header"],
                            compile_context_path=ctx,
                        )

    def test_mixed_inherited_and_replacement_tables_both_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            files = _write_minimal_english_set(work, count=3)
            inherited = work / "inherited_classes.c"
            replaced = work / "project_characters.c"
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/data_classes.c",
                        source_path=inherited,
                        object_path=work / "data_classes.o",
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/data_characters.c",
                        source_path=replaced,
                        object_path=work / "data_characters.o",
                    ),
                ],
            )
            inherited.write_text(
                '#include "global.h"\n#include "bmunit.h"\n'
                "const struct ClassData gInheritedClasses[] = {{.nameTextId = 2, .descTextId = 2}};\n",
                encoding="ascii",
            )
            replaced.write_text(
                '#include "global.h"\n#include "bmunit.h"\n'
                "const struct CharacterData gProjectChars[] = {{.nameTextId = 0, .descTextId = 2}};\n",
                encoding="ascii",
            )
            report = admit_english_catalog(
                english_texts_path=files["texts"],
                english_definitions_path=files["defs"],
                target_header_path=files["header"],
                compile_context_path=ctx,
            )
            self.assertEqual(report["reference_admission"]["observed_unit_count"], 2)
            self.assertEqual(report["reference_admission"]["retained_field_count"], 4)

            # Mutate inherited unit -> rejected.
            inherited.write_text(
                '#include "global.h"\n#include "bmunit.h"\n'
                "const struct ClassData gInheritedClasses[] = {{.nameTextId = 2, .descTextId = 3}};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "outside the active message set"):
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    compile_context_path=ctx,
                )

            # Restore inherited, mutate replaced project unit -> rejected.
            inherited.write_text(
                '#include "global.h"\n#include "bmunit.h"\n'
                "const struct ClassData gInheritedClasses[] = {{.nameTextId = 1, .descTextId = 2}};\n",
                encoding="ascii",
            )
            replaced.write_text(
                '#include "global.h"\n#include "bmunit.h"\n'
                "const struct CharacterData gProjectChars[] = {{.nameTextId = 4, .descTextId = 1}};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "outside the active message set"):
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    compile_context_path=ctx,
                )

    def test_per_unit_make_observations_do_zero_work_when_unchanged_and_rebuild_only_changed_unit(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            shared_h = work / "shared.h"
            shared_h.write_text("#define SHARED_MSG_ID 1\n", encoding="ascii")
            u1_src = work / "u1.c"
            u2_src = work / "u2.c"
            u1_src.write_text(
                '#include "global.h"\n#include "shared.h"\n'
                "void U1(void) { GetStringFromIndex(SHARED_MSG_ID); }\n",
                encoding="ascii",
            )
            u2_src.write_text(
                '#include "global.h"\nvoid U2(void) { GetStringFromIndex(2); }\n',
                encoding="ascii",
            )
            u1_obs = work / "u1.textobs.json"
            u2_obs = work / "u2.textobs.json"
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/u1.c",
                        source_path=u1_src,
                        object_path=work / "u1.o",
                        extra_flags=("-I" + str(work),),
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/u2.c",
                        source_path=u2_src,
                        object_path=work / "u2.o",
                        extra_flags=("-I" + str(work),),
                    ),
                ],
            )
            mk = work / "obs.mk"
            mk.write_text(
                f"PYTHON := {sys.executable}\n"
                f"CTX := {ctx}\n"
                f"all: {u1_obs} {u2_obs}\n"
                f"{u1_obs}: {u1_src} $(CTX)\n"
                f"\t@echo REBUILD u1\n"
                f"\t@$(PYTHON) -B -m scripts.localization.game_catalog observe-unit "
                f"--compile-context $(CTX) --logical-source src/u1.c --output $@ --depfile {work}/u1.textobs.d\n"
                f"{u2_obs}: {u2_src} $(CTX)\n"
                f"\t@echo REBUILD u2\n"
                f"\t@$(PYTHON) -B -m scripts.localization.game_catalog observe-unit "
                f"--compile-context $(CTX) --logical-source src/u2.c --output $@ --depfile {work}/u2.textobs.d\n"
                f"-include {work}/u1.textobs.d {work}/u2.textobs.d\n",
                encoding="ascii",
            )
            env = {**os.environ, "PYTHONPATH": str(ROOT)}
            cold = subprocess.run(
                ["make", "--no-print-directory", "-f", str(mk), "all"],
                cwd=ROOT, capture_output=True, text=True, env=env, timeout=60,
            )
            self.assertEqual(cold.returncode, 0, cold.stdout + cold.stderr)
            self.assertEqual(cold.stdout.splitlines(), ["REBUILD u1", "REBUILD u2"])
            m1_before = u1_obs.stat().st_mtime_ns
            m2_before = u2_obs.stat().st_mtime_ns

            # Unchanged warm build must execute ZERO observe-unit commands.
            warm = subprocess.run(
                ["make", "--no-print-directory", "-f", str(mk), "all"],
                cwd=ROOT, capture_output=True, text=True, env=env, timeout=60,
            )
            self.assertEqual(warm.returncode, 0, warm.stdout + warm.stderr)
            self.assertNotIn("REBUILD", warm.stdout)
            self.assertEqual(u1_obs.stat().st_mtime_ns, m1_before)
            self.assertEqual(u2_obs.stat().st_mtime_ns, m2_before)

            # Updating shared.h with a non-semantic change must rebuild u1 once and
            # then run ZERO rebuilds on the following unchanged build (no mtime stall).
            time.sleep(0.05)
            shared_h.write_text("#define SHARED_MSG_ID 1\n#define UNRELATED 2\n", encoding="ascii")
            non_sem = subprocess.run(
                ["make", "--no-print-directory", "-f", str(mk), "all"],
                cwd=ROOT, capture_output=True, text=True, env=env, timeout=60,
            )
            self.assertEqual(non_sem.returncode, 0, non_sem.stdout + non_sem.stderr)
            self.assertEqual(non_sem.stdout.splitlines(), ["REBUILD u1"])
            warm_after_non_sem = subprocess.run(
                ["make", "--no-print-directory", "-f", str(mk), "all"],
                cwd=ROOT, capture_output=True, text=True, env=env, timeout=60,
            )
            self.assertEqual(warm_after_non_sem.returncode, 0, warm_after_non_sem.stdout + warm_after_non_sem.stderr)
            self.assertNotIn("REBUILD", warm_after_non_sem.stdout)

            # Updating shared.h (only included by u1.c via generated .textobs.d) must rebuild ONLY u1!
            time.sleep(0.05)
            shared_h.write_text("#define SHARED_MSG_ID 5\n", encoding="ascii")
            inc = subprocess.run(
                ["make", "--no-print-directory", "-f", str(mk), "all"],
                cwd=ROOT, capture_output=True, text=True, env=env, timeout=60,
            )
            self.assertEqual(inc.returncode, 0, inc.stdout + inc.stderr)
            self.assertEqual(inc.stdout.splitlines(), ["REBUILD u1"])
            self.assertEqual(u2_obs.stat().st_mtime_ns, m2_before)
            # And validating against target_count=3 now rejects u1's updated ID 5 using the cached .textobs.json!
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

    def test_release_o2_static_const_text_bg_scalar_arrays_cross_unit_and_type_precision(self):
        from scripts.localization.game_catalog.compiled_inputs import (
            _parse_dwarf_int,
            load_valid_portrait_ids,
        )

        # DWARF int helper: empty input and DW_OP_plus_uconst block.
        self.assertIsNone(_parse_dwarf_int(""))
        self.assertIsNone(_parse_dwarf_int("(data1)"))
        self.assertEqual(
            _parse_dwarf_int("2 byte block: 23 0c \t(DW_OP_plus_uconst: 12)"),
            12,
        )

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            # Fail-closed portrait registry loader.
            with self.assertRaises(CompiledInputError):
                load_valid_portrait_ids(work)

            src1 = work / "u1.c"
            src2 = work / "u2.c"
            ctx_single = _write_context(
                work / "ctx1.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/u1.c",
                        source_path=src1,
                        object_path=work / "u1.o",
                        extra_flags=("-O2", "-g0", "-DNDEBUG"),
                    )
                ],
            )
            ctx_pair = _write_context(
                work / "ctx2.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/u1.c",
                        source_path=src1,
                        object_path=work / "u1.o",
                        extra_flags=("-O2", "-g0", "-DNDEBUG"),
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/u2.c",
                        source_path=src2,
                        object_path=work / "u2.o",
                        extra_flags=("-O2", "-g0", "-DNDEBUG"),
                    ),
                ],
            )

            # Release -O2 static const table and static const struct must NOT be folded away.
            for body in (
                "static const u16 sIds[2] = {1, 99}; void F(void) { GetStringFromIndex(sIds[1]); }",
                '#include "bmitem.h"\nstatic const struct ItemData sItem = {.nameTextId = 99}; u16 G(void) { return sItem.nameTextId; }',
                '#include "sio.h"\nconst struct LinkArenaRuleInfo r = {.labelTextId = 1, .optionTextId = {2, 99}};',
                '#include "eventscript.h"\n#include "EAstdlib.h"\n#include "eventcall.h"\n#include "EA_Standard_Library/Convo_Helpers.h"\n'
                "CONST_DATA EventScr EvBg[] = { Text_BG(1, 99) EvtReturn };",
                "const u16 gUnitIds[] = {100, 200}; void F(int i) { GetStringFromIndex(gUnitIds[i] != 0 ? 1 : 99); }",
                "const u16 gIds[] = {1, 2}; void F(int i) { GetStringFromIndex(gIds[i] + 1); }",
                "void F1(void) { static const struct A { u16 other; u16 pad; } x = {1, 0}; (void)x; }\n"
                "void F2(void) { static const struct B { u16 msgId; u16 pad; } x = {99, 0}; (void)x; }",
            ):
                with self.subTest(reject_body=body[:65]):
                    src1.write_text('#include "global.h"\n' + body + "\n", encoding="ascii")
                    with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                        validate_compiled_references(ctx_single, target_count=3)

            # Valid precision controls that must NOT falsely fail.
            for body in (
                '#include "expansion_locale.h"\nvoid Sink(void *);\n'
                "struct E { ExpansionMsgId msg; }; void F(void) { struct E e = {.msg = 99}; Sink(&e); }",
                "const u16 gUnitIds[] = {100, 200}; void F(int i) { GetStringFromIndex(gUnitIds[i] != 0 ? 1 : 2); }",
                "void F1(void) { static const struct A { u16 other; u16 pad; } x = {99, 0}; (void)x; }\n"
                "void F2(void) { static const struct B { u16 msgId; u16 pad; } x = {1, 0}; (void)x; }",
                '#include "eventscript.h"\n#include "EAstdlib.h"\n#include "eventcall.h"\n#include "EA_Standard_Library/Convo_Helpers.h"\n'
                "CONST_DATA EventScr EvBg[] = { Text_BG(1, 2) EvtReturn };",
            ):
                with self.subTest(accept_body=body[:65]):
                    src1.write_text('#include "global.h"\n' + body + "\n", encoding="ascii")
                    validate_compiled_references(ctx_single, target_count=3)

            # Cross-unit >64-element global array and static-shadowing isolation.
            src1.write_text(
                '#include "global.h"\nconst u16 gBigIds[70] = { [0] = 1, [69] = 99 };\n',
                encoding="ascii",
            )
            src2.write_text(
                '#include "global.h"\nextern const u16 gBigIds[70];\n'
                "void ReadBig(int i) { GetStringFromIndex(gBigIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_pair, target_count=3)

            # Static array in u2 must NOT shadow global array in u1 for another consumer.
            src1.write_text(
                '#include "global.h"\nconst u16 gShared[2] = { 1, 99 };\n'
                "extern void ReadGlobal(int i);\n"
                "void CallGlobal(int i) { GetStringFromIndex(gShared[i]); }\n",
                encoding="ascii",
            )
            src2.write_text(
                '#include "global.h"\nstatic const u16 gShared[2] = { 0, 1 };\n'
                "void ReadLocal(int i) { GetStringFromIndex(gShared[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_pair, target_count=3)

    def test_pr530_review_native_bytes_opcodes_item_tact_and_char_substitutions(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            # 1. Native bytes vs localized normalization:
            #    [LQuote] = 0x41, 0x41 -> 2048 reps + NUL = 4097 native bytes (> 0x1000) -> REJECT!
            defs_custom = work / "defs_custom.txt"
            defs_custom.write_text(
                "[X] = 0x00\n[NL] = 0x01\n[LQuote] = 0x41, 0x41\n[TAB] = 0x81, 0x40\n"
                "[BadExt] = 0x80, 0xFF\n[Bad1B] = 0x1E\n[Char0] = 0x80, 0x12\n",
                encoding="ascii",
            )
            hdr = work / "msg.h"
            hdr.write_text(
                "#ifndef MSG_H\n#define MSG_H\n"
                "#define MSG_000 0x0000\n#define MSG_001 0x0001\n#define MSG_002 0x0002\n"
                "#define MSG_COUNT 0x0003\n#endif\n",
                encoding="ascii",
            )
            texts = work / "texts.txt"
            texts.write_text(
                "## MSG_000\n" + "[LQuote]" * 2048 + "[X]\n"
                "## MSG_001\nOk[X]\n## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "4097 bytes"):
                admit_english_catalog(
                    english_texts_path=texts,
                    english_definitions_path=defs_custom,
                    target_header_path=hdr,
                    event_root_path=work,
                )

            #    Stock [TAB] = 0x81, 0x40 -> multi-line exact 4096 native bytes (>5000 UTF-8) -> PASS!
            #    204 chunks of ("[TAB]"*10 + "[NL]") = 204 * 21 = 4284 -> use 195 * 21 = 4095 + NUL = 4096B!
            texts.write_text(
                "## MSG_000\n" + ("[TAB]" * 10 + "[NL]") * 195 + "[X]\n"
                "## MSG_001\nOk[X]\n## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            ok = admit_english_catalog(
                english_texts_path=texts,
                english_definitions_path=defs_custom,
                target_header_path=hdr,
                event_root_path=work,
            )
            self.assertEqual(ok["storage"]["max_payload_bytes"], 4096)

            # 2. Unsupported 0x80 FF and 0x1E opcodes MUST fail English admission!
            for bad_tok in ("[BadExt]", "[Bad1B]"):
                with self.subTest(bad_tok=bad_tok):
                    texts.write_text(
                        f"## MSG_000\n{bad_tok}[X]\n## MSG_001\nOk[X]\n## MSG_002\nOk[X]\n",
                        encoding="ascii",
                    )
                    with self.assertRaisesRegex(GameCatalogError, "unsupported.*control"):
                        admit_english_catalog(
                            english_texts_path=texts,
                            english_definitions_path=defs_custom,
                            target_header_path=hdr,
                            event_root_path=work,
                        )

            # 3. Item name (GetItemName -> StrInsertTact) with 256 ASCII + NUL (257B) MUST fail
            #    even with zero substitution tokens; 255B multi-line passes; dialogue 2000B passes.
            def _wrapped_ascii(ch: str, total: int) -> str:
                out = []
                rem = total
                while rem > 0:
                    if rem <= 24:
                        out.append(ch * rem)
                        rem = 0
                    else:
                        out.append(ch * 23 + "[NL]")
                        rem -= 24
                return "".join(out)

            texts.write_text(
                "## MSG_000\n" + _wrapped_ascii("D", 2000) + "[X]\n"
                "## MSG_001\n" + _wrapped_ascii("I", 256) + "[X]\n"
                "## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "Tact transform scratch buffer"):
                admit_english_catalog(
                    english_texts_path=texts,
                    english_definitions_path=defs_custom,
                    target_header_path=hdr,
                    event_root_path=work,
                    item_name_targets=(1,),
                )
            texts.write_text(
                "## MSG_000\n" + _wrapped_ascii("D", 2000) + "[X]\n"
                "## MSG_001\n" + _wrapped_ascii("I", 252) + "[X]\n"
                "## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            admit_english_catalog(
                english_texts_path=texts,
                english_definitions_path=defs_custom,
                target_header_path=hdr,
                event_root_path=work,
                item_name_targets=(1,),
            )

            # 4. Character-name substitutions: 300B character name + 3 [Char0] controls = 901B > 0x356 -> FAIL!
            texts.write_text(
                "## MSG_000\n[Char0][Char0][Char0][X]\n"
                "## MSG_001\n" + _wrapped_ascii("C", 300) + "[X]\n"
                "## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "901 bytes.*0x356"):
                admit_english_catalog(
                    english_texts_path=texts,
                    english_definitions_path=defs_custom,
                    target_header_path=hdr,
                    event_root_path=work,
                    character_name_targets=(1,),
                )
            #    20B character name + 3 [Char0] controls = 61B <= 0x356 -> PASS!
            texts.write_text(
                "## MSG_000\n[Char0][Char0][Char0][X]\n"
                "## MSG_001\n" + "C" * 20 + "[X]\n"
                "## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            admit_english_catalog(
                english_texts_path=texts,
                english_definitions_path=defs_custom,
                target_header_path=hdr,
                event_root_path=work,
                character_name_targets=(1,),
            )

    def test_pr530_review_optimize_ifdef_event_checks_auto_arrays_and_nested_inits(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = work / "probe.c"

            # 1. Release -O2 preprocessing preserves __OPTIMIZE__ branches!
            src.write_text(
                '#include "global.h"\n'
                "void OptOnly(void) {\n"
                "#ifdef __OPTIMIZE__\n"
                "    GetStringFromIndex(99);\n"
                "#else\n"
                "    GetStringFromIndex(1);\n"
                "#endif\n"
                "}\n",
                encoding="ascii",
            )
            ctx_rel = _write_context(
                work / "ctx_rel.json",
                [_unit_dict(self.compiler, logical_source="src/probe.c", source_path=src,
                            object_path=work / "probe_rel.o", extra_flags=("-O2", "-g0", "-DNDEBUG"))],
            )
            ctx_dbg = _write_context(
                work / "ctx_dbg.json",
                [_unit_dict(self.compiler, logical_source="src/probe.c", source_path=src,
                            object_path=work / "probe_dbg.o", extra_flags=("-O0", "-g2"))],
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_rel, target_count=3)
            validate_compiled_references(ctx_dbg, target_count=3)

            # 2. Event check opcodes (CHECK_EVENTID/CHECK_EVBIT/CHECK_MODE) preserve EVT_SLOT_2!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "EAstdlib.h"\n'
                "CONST_DATA EventListScr EventScr_SlotPreserved[] = {\n"
                "    SVAL(EVT_SLOT_2, 99)\n"
                "    CHECK_EVENTID(1)\n"
                "    CHECK_MODE\n"
                "    TEXTSHOW(-1)\n"
                "    TEXTEND\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_dbg, target_count=3)

            # 3. Finite automatic stack arrays (like src/classchg-event.c msgs[3]) are admitted!
            src.write_text(
                '#include "global.h"\n'
                "void StackArr(int i) {\n"
                "    const u16 ids[2] = { 1, 99 };\n"
                "    GetStringFromIndex(ids[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_dbg, target_count=3)

            #    Non-constant finite automatic array fails closed!
            src.write_text(
                '#include "global.h"\n'
                "void UnresolvedStackArr(int i, u16 dyn) {\n"
                "    u16 ids[2] = { 1, dyn };\n"
                "    GetStringFromIndex(ids[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant initializer"):
                validate_compiled_references(ctx_dbg, target_count=3)

            # 4. Nested automatic struct initializers resolve each nested field against its
            #    declaring DWARF struct type (catching Inner.msgId=99 and excluding Inner.helpId=ExpansionMsgId).
            src.write_text(
                '#include "global.h"\n#include "expansion_locale.h"\n'
                "struct Inner { u16 msgId; ExpansionMsgId helpId; };\n"
                "struct Outer { u16 textId; struct Inner inner; };\n"
                "void NestedBad(void) {\n"
                "    struct Outer o = { .textId = 1, .inner = { .msgId = 99, .helpId = 1 } };\n"
                "    (void)o;\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_dbg, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "expansion_locale.h"\n'
                "struct Inner { u16 msgId; ExpansionMsgId helpId; };\n"
                "struct Outer { u16 textId; struct Inner inner; };\n"
                "void NestedExcludedOk(void) {\n"
                "    struct Outer o = { .textId = 1, .inner = { .msgId = 1, .helpId = 999 } };\n"
                "    (void)o;\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx_dbg, target_count=3)

    def test_pr530_round3_tact_item_raw_insertion_helpbox_opcodes_byte_tables_and_dominating_guards(self):
        # 1. Localized reusable validator rejects unsupported 0x80 FF opcode by default!
        with self.assertRaisesRegex(ControlStreamError, "unsupported extended control 0x80 0xFF"):
            validate_final_payload_storage(
                b"\x80\xff\x00",
                source_name="loc-bad-opcode",
                max_storage_bytes=0x1600,
                english_native_buffers=False,
            )

        # 2. Raw replacement size vs localized 0x100 insertion-buffer capacity:
        #    single [Char0] with 300B name fits 0x400 output (301B) but overflows 0x100 insertion buffer!
        with self.assertRaisesRegex(ControlStreamError, "0x100-byte insertion buffer"):
            validate_final_payload_storage(
                b"\x80\x12\x00",
                source_name="loc-char-insertion",
                max_storage_bytes=0x1600,
                english_native_buffers=False,
                char_substitution_max_bytes=300,
                char_raw_max_bytes=301,
            )

        # 3. Post-Tact item replacement expansion: item = "[Tact][X]", 200x [Item] exceeds 0x356!
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            defs = work / "defs.txt"
            defs.write_text(
                "[X] = 0x00\n[NL] = 0x01\n[Tact] = 0x80, 0x20\n[Item] = 0x80, 0x22\n",
                encoding="ascii",
            )
            hdr = work / "msg.h"
            hdr.write_text(
                "#ifndef MSG_H\n#define MSG_H\n"
                "#define MSG_000 0x0000\n#define MSG_001 0x0001\n#define MSG_002 0x0002\n"
                "#define MSG_COUNT 0x0003\n#endif\n",
                encoding="ascii",
            )
            texts = work / "texts.txt"
            texts.write_text(
                "## MSG_000\n" + "[Item]" * 200 + "[X]\n"
                "## MSG_001\n[Tact][X]\n## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "0x356-byte transform output buffer"):
                admit_english_catalog(
                    english_texts_path=texts,
                    english_definitions_path=defs,
                    target_header_path=hdr,
                    event_root_path=work,
                    item_name_targets=(1,),
                )

            # 4. Help-box consumer routes through StringInsertSpecialPrefixIfNeeded():
            #    substitution-free > 0x356 B renders directly from buffer1 (PASS!), whereas
            #    any payload containing a substitution (e.g. [Tact]) exceeding 0x356 B MUST FAIL!
            def _wrap(ch: str, total: int) -> str:
                out = []
                rem = total
                while rem > 0:
                    if rem <= 24:
                        out.append(ch * rem)
                        rem = 0
                    else:
                        out.append(ch * 23 + "[NL]")
                        rem -= 24
                return "".join(out)

            texts.write_text(
                "## MSG_000\n" + _wrap("H", 1080) + "[X]\n"
                "## MSG_001\n" + _wrap("D", 2000) + "[X]\n"
                "## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            admit_english_catalog(
                english_texts_path=texts,
                english_definitions_path=defs,
                target_header_path=hdr,
                event_root_path=work,
                special_transform_targets=(0,),
            )
            texts.write_text(
                "## MSG_000\n" + _wrap("H", 845) + "[Tact][X]\n"
                "## MSG_001\n" + _wrap("D", 2000) + "[X]\n"
                "## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "0x356-byte transform output buffer"):
                admit_english_catalog(
                    english_texts_path=texts,
                    english_definitions_path=defs,
                    target_header_path=hdr,
                    event_root_path=work,
                    special_transform_targets=(0,),
                )

            # 5. Byte-sized (u8) finite message-ID tables (global AND automatic) are admitted!
            src = work / "probe_r3.c"
            ctx = _write_context(
                work / "ctx_r3.json",
                [_unit_dict(self.compiler, logical_source="src/probe_r3.c", source_path=src,
                            object_path=work / "probe_r3.o", extra_flags=("-O0", "-g2"))],
            )
            src.write_text(
                '#include "global.h"\nconst u8 gIds[2] = { 1, 99 };\n'
                "void ByteGlobal(int i) { GetStringFromIndex(gIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "void ByteLocal(int i) { const u8 ids[2] = { 1, 99 }; GetStringFromIndex(ids[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 6. Non-dominating comparison must NOT act as an excluding sentinel guard!
            src.write_text(
                '#include "global.h"\n'
                "void NonDom(int i) {\n"
                "    const u16 ids[2] = { 1, 99 };\n"
                "    if (ids[i] == 99) GetStringFromIndex(ids[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            #    True dominating else-guard excludes ONLY the guarded sentinel!
            src.write_text(
                '#include "global.h"\n'
                "void DomElse(int i) {\n"
                "    const u16 ids[2] = { 1, 0xFFFF };\n"
                "    if (ids[i] == 0xFFFF) { return; } else { GetStringFromIndex(ids[i]); }\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 7. Reachable writes to initialized automatic arrays are included in value analysis!
            src.write_text(
                '#include "global.h"\n'
                "void WrittenInit(int i) {\n"
                "    u16 ids[2] = { 1, 2 };\n"
                "    ids[1] = 99;\n"
                "    GetStringFromIndex(ids[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "void WrittenNonConst(int i, u16 dyn) {\n"
                "    u16 ids[2] = { 1, 2 };\n"
                "    ids[1] = dyn;\n"
                "    GetStringFromIndex(ids[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant initializer"):
                validate_compiled_references(ctx, target_count=3)

    def test_pr530_round4_choice_msgid_exact_sentinel_exit_event_box_zero_name_and_block_comments(self):
        from scripts.localization.game_locales.coverage import load_fe8u_target_ids

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            # 1. Block comments act as token separators per ISO C (#define MSG_COUNT/**/0x0003)!
            hdr = work / "msg_comment.h"
            hdr.write_text(
                "#ifndef MSG_H\n#define MSG_H\n"
                "#define MSG_000/**/0x0000\n#define MSG_001/**/0x0001\n#define MSG_002/**/0x0002\n"
                "#define MSG_COUNT/**/0x0003\n#endif\n",
                encoding="ascii",
            )
            self.assertEqual(len(load_fe8u_target_ids(hdr)), 3)

            defs = work / "defs.txt"
            defs.write_text("[X] = 0x00\n[NL] = 0x01\n", encoding="ascii")
            src = work / "probe_r4.c"
            ctx = _write_context(
                work / "ctx_r4.json",
                [_unit_dict(self.compiler, logical_source="src/probe_r4.c", source_path=src,
                            object_path=work / "probe_r4.o", extra_flags=("-O0", "-g2"))],
            )

            # 2. ChoiceEntryInfo.msgid is registered and bounds-checked!
            src.write_text(
                '#include "global.h"\n#include "scene.h"\n'
                "const struct ChoiceEntryInfo gChoices[1] = {{ .msgid = 99 }};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 3. Sentinel guard bound to exact indexed operand & unchanged index!
            src.write_text(
                '#include "global.h"\n'
                "void WrongIdx(int i, int j) {\n"
                "    const u16 ids[2] = { 1, 99 };\n"
                "    if (ids[j] != 99) { GetStringFromIndex(ids[i]); }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 4. Conditional nested return in Case C is NOT an unconditional exit!
            src.write_text(
                '#include "global.h"\n'
                "void PartialExit(int i, int flag) {\n"
                "    const u16 ids[2] = { 1, 99 };\n"
                "    if (ids[i] == 99) { if (flag) return; }\n"
                "    GetStringFromIndex(ids[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 5. Event-box mode 3 (TUTORIALTEXTBOXSTART; TEXTSHOW(1)) routes through
            #    StringInsertSpecialPrefixIfNeeded(): substitution-free 1080B passes without
            #    any SHA-256 whitelist, while 845B + [Tact] (> 0x356) fails!
            defs_r4_tact = work / "defs_r4_tact.txt"
            defs_r4_tact.write_text("[X] = 0x00\n[NL] = 0x01\n[Tact] = 0x80, 0x20\n", encoding="ascii")
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "EAstdlib.h"\n'
                "CONST_DATA EventListScr EventScr_TutBox[] = {\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(1)\n"
                "    TEXTEND\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            texts = work / "texts.txt"
            texts.write_text(
                "## MSG_000\nOk[X]\n"
                "## MSG_001\n" + ("B" * 23 + "[NL]") * 45 + "[X]\n"
                "## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            admit_english_catalog(
                english_texts_path=texts,
                english_definitions_path=defs_r4_tact,
                target_header_path=hdr,
                compile_context_path=ctx,
                event_root_path=work,
            )
            texts.write_text(
                "## MSG_000\nOk[X]\n"
                "## MSG_001\n" + ("B" * 23 + "[NL]") * 36 + "[Tact][X]\n"
                "## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "0x356-byte transform output buffer"):
                admit_english_catalog(
                    english_texts_path=texts,
                    english_definitions_path=defs_r4_tact,
                    target_header_path=hdr,
                    compile_context_path=ctx,
                    event_root_path=work,
                )

            # 6. Zero-valued ItemData.nameTextId == 0 with 256B+NUL -> FAIL 0x100 Tact limit!
            src.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "const struct ItemData gTestItems[1] = {{ .nameTextId = 0 }};\n",
                encoding="ascii",
            )
            texts.write_text(
                "## MSG_000\n" + "I" * 256 + "[X]\n"
                "## MSG_001\nOk[X]\n"
                "## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "Tact transform scratch buffer"):
                admit_english_catalog(
                    english_texts_path=texts,
                    english_definitions_path=defs,
                    target_header_path=hdr,
                    compile_context_path=ctx,
                    event_root_path=work,
                )

    def test_pr530_round5_article_prefix_event_padding_goto_and_validator_deps(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            defs = work / "defs.txt"
            defs.write_text("[X] = 0x00\n[NL] = 0x01\n[Tact] = 0x80, 0x20\n", encoding="ascii")
            hdr = work / "msg.h"
            hdr.write_text(
                "#ifndef MSG_H\n#define MSG_H\n"
                "#define MSG_000 0x0000\n#define MSG_001 0x0001\n#define MSG_002 0x0002\n"
                "#define MSG_COUNT 0x0003\n#endif\n",
                encoding="ascii",
            )
            texts = work / "texts.txt"
            src = work / "probe_r5.c"
            ctx = _write_context(
                work / "ctx_r5.json",
                [_unit_dict(self.compiler, logical_source="src/probe_r5.c", source_path=src,
                            object_path=work / "probe_r5.o", extra_flags=("-O0", "-g2"))],
            )

            # 1a. Normal vowel-initial item: 255 'I' bytes + NUL + "an " (3B) = 259B > 0x100 -> FAIL!
            src.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "const struct ItemData gTestItem = { .nameTextId = 1, .number = 0x01 };\n",
                encoding="ascii",
            )
            _, ref_info = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(ref_info["item_article_kinds"]["0x0001"], "indefinite")
            texts.write_text(
                "## MSG_000\nOk[X]\n## MSG_001\n" + "I" * 255 + "[X]\n## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "article prefix"):
                admit_english_catalog(
                    english_texts_path=texts,
                    english_definitions_path=defs,
                    target_header_path=hdr,
                    compile_context_path=ctx,
                    event_root_path=work,
                )
            # 252 'I' bytes + NUL + "an " (3B) = 256B == 0x100 fits storage (while #375 rejects overwide labels).
            validate_final_payload_storage(
                b"I" * 252 + b"\x00",
                source_name="item-indef-fit",
                max_storage_bytes=0x1000,
                english_native_buffers=True,
                native_english=True,
                force_tact_transform=True,
                item_article_kind="indefinite",
            )

            # 1b. ITEM_JUNAFRUIT (0xB7): "Some " (5B) -> 251 'J' + NUL + 5 = 257 > 0x100 -> FAIL!
            src.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "const struct ItemData gTestJuna = { .nameTextId = 1, .number = 0xB7 };\n",
                encoding="ascii",
            )
            _, ref_info = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(ref_info["item_article_kinds"]["0x0001"], "juna_fruit")
            texts.write_text(
                "## MSG_000\nOk[X]\n## MSG_001\n" + "J" * 251 + "[X]\n## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "5-byte article prefix"):
                admit_english_catalog(
                    english_texts_path=texts,
                    english_definitions_path=defs,
                    target_header_path=hdr,
                    compile_context_path=ctx,
                    event_root_path=work,
                )
            # 250 'J' + NUL + 5 = 256 == 0x100 fits storage.
            validate_final_payload_storage(
                b"J" * 250 + b"\x00",
                source_name="item-juna-fit",
                max_storage_bytes=0x1000,
                english_native_buffers=True,
                native_english=True,
                force_tact_transform=True,
                item_article_kind="juna_fruit",
            )

            # 1c. No-article exemption (ITEM_LANCE_REGINLEIF = 0x78): 255 'R' + NUL = 256 fits storage!
            src.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "const struct ItemData gTestReg = { .nameTextId = 1, .number = 0x78 };\n",
                encoding="ascii",
            )
            _, ref_info = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(ref_info["item_article_kinds"]["0x0001"], "none")
            validate_final_payload_storage(
                b"R" * 255 + b"\x00",
                source_name="item-no-article-fit",
                max_storage_bytes=0x1000,
                english_native_buffers=True,
                native_english=True,
                force_tact_transform=True,
                item_article_kind="none",
            )

            # 2a. Fixed-size EventScr with trailing zero padding still catches invalid message 99!
            src.write_text(
                '#include "global.h"\n#include "eventscript.h"\n'
                "CONST_DATA EventScr ev[4] = { EvtTextShow(99) EvtReturn };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 2b. Undecodable reachable EventScr fails closed instead of silently returning None!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n'
                "CONST_DATA EventScr ev_bad[2] = { 0xDEADBEEF, 0 };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "undecodable EventScr bytecode"):
                validate_compiled_references(ctx, target_count=3)

            # 3. Unconditional goto to label before consumer does NOT exclude guarded value 99!
            src.write_text(
                '#include "global.h"\n'
                "void GotoUse(int i) {\n"
                "    const u16 ids[2] = { 1, 99 };\n"
                "    if (ids[i] == 99) { goto use; }\n"
                "use:\n"
                "    GetStringFromIndex(ids[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 4. modern.mk admission report lists validator modules as normal prerequisites.
            db = subprocess.run(
                [
                    "make",
                    "-pn",
                    "MODERN_BUILD_ROOT=build/r5-dep-check",
                    "expansion-modern-text-admit",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
            report_line = ""
            for line in db.stdout.splitlines():
                if line.startswith("build/r5-dep-check/") and "english-text-admission.json:" in line:
                    report_line = line
                    break
            self.assertTrue(report_line, "expected admission report prerequisite line in make -pn")
            for mod in (
                "scripts/localization/game_catalog/build.py",
                "scripts/localization/game_catalog/control_streams.py",
                "scripts/localization/game_catalog/english_source.py",
            ):
                self.assertIn(mod, report_line)

    def test_pr530_round6_lexical_scope_arrays_and_wm_face_slots(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = work / "probe_r6.c"
            ctx = _write_context(
                work / "ctx_r6.json",
                [_unit_dict(self.compiler, logical_source="src/probe_r6.c", source_path=src,
                            object_path=work / "probe_r6.o", extra_flags=("-O0", "-g2"))],
            )

            # 1a. Sibling blocks with same local array name must not overwrite each other.
            src.write_text(
                '#include "global.h"\n'
                "void SiblingArrays(int i) {\n"
                "    { const u16 ids[2] = { 1, 99 }; GetStringFromIndex(ids[i]); }\n"
                "    { const u16 ids[2] = { 1, 2 }; GetStringFromIndex(ids[i]); }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 1b. Outer sentinel guard must not exempt a shadowed inner local array.
            src.write_text(
                '#include "global.h"\n'
                "void ShadowedGuard(int i) {\n"
                "    const u16 ids[2] = { 1, 2 };\n"
                "    if (ids[i] != 99) {\n"
                "        const u16 ids[2] = { 1, 99 };\n"
                "        GetStringFromIndex(ids[i]);\n"
                "    }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 1c. Sibling local array must not shadow a file-scope global array used outside the block.
            src.write_text(
                '#include "global.h"\n'
                "static const u16 gSiblingIds[2] = { 1, 99 };\n"
                "void GlobalAfterLocal(int i) {\n"
                "    { const u16 gSiblingIds[2] = { 1, 2 }; GetStringFromIndex(gSiblingIds[i]); }\n"
                "    GetStringFromIndex(gSiblingIds[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 1d. Valid sibling blocks with distinct valid arrays pass cleanly.
            src.write_text(
                '#include "global.h"\n'
                "void ValidSiblings(int i) {\n"
                "    { const u16 ids[2] = { 0, 1 }; GetStringFromIndex(ids[i]); }\n"
                "    { const u16 ids[2] = { 1, 2 }; GetStringFromIndex(ids[i]); }\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 2a. WM_SHOWPORTRAIT slot 2 exceeds WMFaceHolderProc.faceWrapper[2] (0..1).
            src.write_text(
                '#include "global.h"\n#include "eventscript.h"\n'
                "CONST_DATA EventScr ev_wm_show_oob[] = {\n"
                "    WmEvtShowPortrait(2, 2, 0, 0)\n"
                "    EvtReturn\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "WM_SHOWPORTRAIT.*0\\.\\.1"):
                validate_compiled_references(ctx, target_count=3, valid_portrait_ids={2})

            # 2b. WM_CLEARPORTRAIT slot 2 exceeds WMFaceHolderProc.faceWrapper[2] (0..1).
            src.write_text(
                '#include "global.h"\n#include "eventscript.h"\n'
                "CONST_DATA EventScr ev_wm_clear_oob[] = {\n"
                "    WmEvtClearPortrait(2, 0, 0)\n"
                "    EvtReturn\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "WM_CLEARPORTRAIT.*0\\.\\.1"):
                validate_compiled_references(ctx, target_count=3, valid_portrait_ids={2})

            # 2c. Valid world-map face slots 0 and 1 pass cleanly.
            src.write_text(
                '#include "global.h"\n#include "eventscript.h"\n'
                "CONST_DATA EventScr ev_wm_ok[] = {\n"
                "    WmEvtShowPortrait(0, 2, 0, 0)\n"
                "    WmEvtShowPortrait(1, 2, 0, 0)\n"
                "    WmEvtClearPortrait(0, 0, 0)\n"
                "    WmEvtClearPortrait(1, 0, 0)\n"
                "    EvtReturn\n"
                "};\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3, valid_portrait_ids={2})

    def test_pr530_round7_cg_conditional_casts_dwarf_die_strings_legacy_high_bytes_and_tact_consumers(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            defs = work / "defs.txt"
            defs.write_text("[X] = 0x00\n[NL] = 0x01\n[Tact] = 0x80, 0x20\n", encoding="ascii")
            hdr = work / "msg.h"
            hdr.write_text(
                "#ifndef MSG_H\n#define MSG_H\n"
                "#define MSG_000 0x0000\n#define MSG_001 0x0001\n#define MSG_002 0x0002\n"
                "#define MSG_COUNT 0x0003\n#endif\n",
                encoding="ascii",
            )
            texts = work / "texts.txt"
            src = work / "probe_r7.c"
            ctx = _write_context(
                work / "ctx_r7.json",
                [_unit_dict(self.compiler, logical_source="src/probe_r7.c", source_path=src,
                            object_path=work / "probe_r7.o", extra_flags=("-O0", "-g2"))],
            )

            # 1. StartCgText only triggers special-transform limits when payload contains [Tact].
            src.write_text(
                '#include "global.h"\n#include "cgtext.h"\n'
                "void ShowCg(void) { StartCgText(0, 0, 20, 4, 1, 0, 0, 0); }\n",
                encoding="ascii",
            )
            texts.write_text(
                "## MSG_000\nOk[X]\n## MSG_001\n" + ("C" * 20 + "[NL]") * 45 + "[X]\n## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            admit_english_catalog(
                english_texts_path=texts,
                english_definitions_path=defs,
                target_header_path=hdr,
                compile_context_path=ctx,
                event_root_path=work,
            )
            texts.write_text(
                "## MSG_000\nOk[X]\n## MSG_001\n" + ("C" * 20 + "[NL]") * 41 + "[Tact][X]\n## MSG_002\nOk[X]\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(GameCatalogError, "0x356-byte transform output buffer"):
                admit_english_catalog(
                    english_texts_path=texts,
                    english_definitions_path=defs,
                    target_header_path=hdr,
                    compile_context_path=ctx,
                    event_root_path=work,
                )

            # 2. Narrowing/sign casts on table references ((s8)255 == -1) are preserved!
            src.write_text(
                '#include "global.h"\n'
                "const u16 gIds[2] = { 1, 255 };\n"
                "void CastNarrow(int i) { GetStringFromIndex((s8)gIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=256)

            # 3. Distinct block-local structs sharing tag `struct R` across two functions
            #    (one with u16 msgId, one with ExpansionMsgId msgId) keep separate DWARF identities!
            src.write_text(
                '#include "global.h"\n'
                "typedef u16 ExpansionMsgId;\n"
                "void ExcludedFn(void) {\n"
                "    struct R { ExpansionMsgId msgId; };\n"
                "    struct R r = { .msgId = 99 };\n"
                "    (void)r;\n"
                "}\n"
                "void ValidFn(void) {\n"
                "    struct R { u16 msgId; };\n"
                "    struct R r = { .msgId = 99 };\n"
                "    (void)r;\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 4. Call-looking text inside quoted string literals is ignored!
            src.write_text(
                '#include "global.h"\n'
                "void DummySink(const char *s);\n"
                'void QuotedOnly(void) { DummySink("GetStringFromIndex(99)"); }\n',
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 5. Native English consumes high bytes byte-by-byte (0xC4 then invalid 0x80 0x42 -> FAIL!).
            from scripts.localization.game_catalog.control_streams import tokenize_payload
            with self.assertRaisesRegex(ControlStreamError, "unsupported extended control 0x80 0x42"):
                tokenize_payload(b"\xc4\x80B\x00", source_name="native-high-byte", native_english=True)

            # 6. Normal Talk dialogue (> 256 B) with [Tact] passes both EN and localized admission;
            #    item-name (StrInsertTact) consumer with [Tact] (> 256 B) still fails.
            validate_final_payload_storage(
                b"D" * 500 + b"\x80\x20\x00",
                source_name="talk-tact-en",
                max_storage_bytes=ENGLISH_STORAGE_BYTES,
                english_native_buffers=True,
                native_english=True,
            )
            validate_final_payload_storage(
                b"D" * 1200 + b"\x80\x20\x00",
                source_name="talk-tact-loc",
                max_storage_bytes=0x1600,
                english_native_buffers=False,
                native_english=False,
            )

    def test_pr530_round8_guard_cast_subscripts_mutable_globals_cast_offset_opcode09_and_suffix(self):
        from scripts.localization.game_catalog.control_streams import tokenize_payload
        from scripts.localization.game_locales.coverage import load_fe8u_target_ids

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            # 1. MSG_COUNT accepts standard C integer suffixes (0x0003u / 0x0003UL).
            for suffix in ("u", "U", "ul", "ULL"):
                hdr = work / f"msg_{suffix}.h"
                hdr.write_text(
                    f"#define MSG_000 0x0000\n#define MSG_001 0x0001\n#define MSG_002 0x0002\n"
                    f"#define MSG_COUNT 0x0003{suffix}\n",
                    encoding="ascii",
                )
                self.assertEqual(len(load_fe8u_target_ids(hdr)), 3)

            # 2. Undefined extended opcode 0x80 0x09 is rejected in strict tokenization.
            with self.assertRaisesRegex(ControlStreamError, "unsupported extended control 0x80 0x09"):
                tokenize_payload(b"\x80\x09\x00", source_name="bad-0x09", strict_opcodes=True)
            with self.assertRaisesRegex(ControlStreamError, "unsupported extended control 0x80 0x09"):
                tokenize_payload(b"\x80\x09\x00", source_name="bad-0x09-en", native_english=True)

            src = work / "probe_r8.c"
            ctx = _write_context(
                work / "ctx_r8.json",
                [_unit_dict(self.compiler, logical_source="src/probe_r8.c", source_path=src,
                            object_path=work / "probe_r8.o", extra_flags=("-O0", "-g2"))],
            )

            # 3. Value-changing cast in guard subscript (ids[(u8)i] != 99) does NOT exempt ids[i].
            src.write_text(
                '#include "global.h"\n'
                "void GuardCastSubscript(int i) {\n"
                "    u16 ids[257] = { [0] = 1, [256] = 99 };\n"
                "    if (ids[(u8)i] != 99) { GetStringFromIndex(ids[i]); }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 4a. Constant write to mutable global table is included in reference validation!
            src.write_text(
                '#include "global.h"\n'
                "u16 gMutIds[2] = { 1, 2 };\n"
                "void MutGlobalConst(int i) { gMutIds[1] = 99; GetStringFromIndex(gMutIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 4b. Non-constant write to mutable global table fails closed!
            src.write_text(
                '#include "global.h"\n'
                "u16 gMutIds2[2] = { 1, 2 };\n"
                "void MutGlobalDyn(int i, u16 dyn) { gMutIds2[1] = dyn; GetStringFromIndex(gMutIds2[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant write"):
                validate_compiled_references(ctx, target_count=3)

            # 5a. Element cast applied BEFORE additive offset: (unsigned char)gIds[i] + 1 == 256 -> FAIL!
            src.write_text(
                '#include "global.h"\n'
                "const u16 gOffIds[1] = { 255 };\n"
                "void CastBeforeOffset(int i) { GetStringFromIndex((unsigned char)gOffIds[i] + 1); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=256)

            # 5b. Parenthesized element cast before offset: ((unsigned char)gIds[i]) + 1 == 256 -> FAIL!
            src.write_text(
                '#include "global.h"\n'
                "const u16 gOffIds2[1] = { 255 };\n"
                "void ParenCastBeforeOffset(int i) { GetStringFromIndex(((unsigned char)gOffIds2[i]) + 1); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=256)

            # 5c. Outer cast wrapping sum: (unsigned char)(gIds[i] + 1) == 0 -> PASS!
            src.write_text(
                '#include "global.h"\n'
                "const u16 gOffIds3[1] = { 255 };\n"
                "void OuterCastAfterOffset(int i) { GetStringFromIndex((unsigned char)(gOffIds3[i] + 1)); }\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=256)

    def test_pr530_round9_unitlist_teamlist_goto_label_sibling_structs_large_bytes_and_static_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = work / "probe_r9.c"
            ctx = _write_context(
                work / "ctx_r9.json",
                [_unit_dict(self.compiler, logical_source="src/probe_r9.c", source_path=src,
                            object_path=work / "probe_r9.o", extra_flags=("-O0", "-g2"))],
            )

            # 1a. UnitListScreenField.labelString is validated.
            src.write_text(
                '#include "global.h"\n#include "unitlistscreen.h"\n'
                "const struct UnitListScreenField gF[1] = {{ .labelString = 99 }};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 1b. LATeamListConfig.menuTextId is validated.
            src.write_text(
                '#include "global.h"\n'
                "struct LATeamListConfig { u16 menuTextId; };\n"
                "const struct LATeamListConfig gTeam[1] = {{ .menuTextId = 99 }};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 2a. goto-label inside `if (ids[i] != 99) { use: ... }` blocks sentinel exemption!
            src.write_text(
                '#include "global.h"\n'
                "void GotoBypassNe(int i, int flag) {\n"
                "    const u16 ids[2] = { 1, 99 };\n"
                "    if (flag) goto use;\n"
                "    if (ids[i] != 99) { use: GetStringFromIndex(ids[i]); }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 2b. goto-label inside `else { use: ... }` also blocks sentinel exemption!
            src.write_text(
                '#include "global.h"\n'
                "void GotoBypassElse(int i, int flag) {\n"
                "    const u16 ids[2] = { 1, 99 };\n"
                "    if (flag) goto use;\n"
                "    if (ids[i] == 99) { return; } else { use: GetStringFromIndex(ids[i]); }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 3. Sibling blocks declaring distinct local `struct R` and `r`:
            #    block 1 has ExpansionMsgId msgId = 99 (excluded), block 2 has u16 msgId = 1 (valid) -> PASS!
            src.write_text(
                '#include "global.h"\n'
                "typedef u16 ExpansionMsgId;\n"
                "void SiblingStructsOk(void) {\n"
                "    { struct R { ExpansionMsgId msgId; }; struct R r = { .msgId = 99 }; (void)r; }\n"
                "    { struct R { u16 msgId; }; struct R r = { .msgId = 1 }; (void)r; }\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)
            #    Flip block 2 to invalid u16 msgId = 99 -> FAIL!
            src.write_text(
                '#include "global.h"\n'
                "typedef u16 ExpansionMsgId;\n"
                "void SiblingStructsBad(void) {\n"
                "    { struct R { ExpansionMsgId msgId; }; struct R r = { .msgId = 99 }; (void)r; }\n"
                "    { struct R { u16 msgId; }; struct R r = { .msgId = 99 }; (void)r; }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 4. Cross-unit byte table > 4096 bytes (`const u8 gBigBytes[4097]`) is retained and checked!
            src_a = work / "unit_a.c"
            src_b = work / "unit_b.c"
            ctx_pair = _write_context(
                work / "ctx_r9_pair.json",
                [
                    _unit_dict(self.compiler, logical_source="src/unit_a.c", source_path=src_a,
                               object_path=work / "unit_a.o", extra_flags=("-O0", "-g2")),
                    _unit_dict(self.compiler, logical_source="src/unit_b.c", source_path=src_b,
                               object_path=work / "unit_b.o", extra_flags=("-O0", "-g2")),
                ],
            )
            src_a.write_text(
                '#include "global.h"\nconst u8 gBigBytes[4097] = { [4096] = 99 };\n',
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\nextern const u8 gBigBytes[4097];\n'
                "void UseBig(int i) { GetStringFromIndex(gBigBytes[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_pair, target_count=3)

            # 5. Unrelated mutable global `gShared` in unit A must NOT poison valid `static const gShared` in unit B!
            src_a.write_text(
                '#include "global.h"\nu16 gShared[2] = { 1, 2 };\n'
                "void MutA(int idx, u16 dyn) { gShared[idx] = dyn; }\n",
                encoding="ascii",
            )
            src_b.write_text(
                '#include "global.h"\nstatic const u16 gShared[2] = { 1, 2 };\n'
                "void UseStaticB(int i) { GetStringFromIndex(gShared[i]); }\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx_pair, target_count=3)

    def test_pr530_round10_brownbox_incbin_typedef_arrays_sideeffects_table_exprs_and_utf8_loader(self):
        from scripts.localization.game_catalog.english_source import load_english_source_entries

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            # 1. Localized UTF-8 loader accepts U+4E00 ('一' = E4 B8 80) without native-byte rejection!
            defs = work / "defs.txt"
            defs.write_text("[X] = 0x00\n[Tact] = 0x80, 0x20\n", encoding="utf-8")
            texts = work / "utf8_texts.txt"
            texts.write_text("## MSG_000\n一[X]\n## MSG_001\nOk[X]\n## MSG_002\nOk[X]\n", encoding="utf-8")
            entries = load_english_source_entries(texts, defs, target_count=3)
            self.assertEqual(entries[0].encoded_bytes, b"\xe4\xb8\x80\x00")

            src = work / "probe_r10.c"
            ctx = _write_context(
                work / "ctx_r10.json",
                [_unit_dict(self.compiler, logical_source="src/probe_r10.c", source_path=src,
                            object_path=work / "probe_r10.o", extra_flags=("-O0", "-g2"))],
            )

            # 2a. StartBrownTextBox, StartBrownTextBoxCore, StartBoxDialogueDrawText validate dangling IDs!
            for snippet in (
                'void F(void) { StartBrownTextBox(99, 0, 0, 0); }\n',
                'void StartBrownTextBoxCore(int x, int y, int textId, int chr, int pal, ProcPtr parent);\n'
                'void F(void) { StartBrownTextBoxCore(0, 0, 99, 0, 0, 0); }\n',
                'void F(void) { StartBoxDialogueDrawText(99, 0, 0); }\n',
            ):
                src.write_text(
                    '#include "global.h"\n#include "popup.h"\n#include "helpbox.h"\n' + snippet,
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                    validate_compiled_references(ctx, target_count=3)

            # 2b. StartBoxDialogueDrawText is registered in special_transform_targets!
            src.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "void F(void) { StartBoxDialogueDrawText(1, 0, 0); }\n",
                encoding="ascii",
            )
            _, summary = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, summary["special_transform_targets"])

            # 3. INCBIN-backed message table fails closed instead of silently publishing fabricated {0}!
            src_inc = work / "inc_a.c"
            src_use = work / "inc_b.c"
            unit_inc = _unit_dict(
                self.compiler,
                logical_source="src/inc_a.c",
                source_path=src_inc,
                object_path=work / "inc_a.o",
                extra_flags=("-O0", "-g2"),
            )
            unit_inc["preprocessor_argv"] = ["dummy-preproc"]
            ctx_inc = _write_context(
                work / "ctx_inc.json",
                [
                    unit_inc,
                    _unit_dict(self.compiler, logical_source="src/inc_b.c", source_path=src_use,
                               object_path=work / "inc_b.o", extra_flags=("-O0", "-g2")),
                ],
            )
            src_inc.write_text(
                '#include "global.h"\nconst u16 gIncbinIds[] = INCBIN_U16("nonexistent.bin");\n',
                encoding="ascii",
            )
            src_use.write_text(
                '#include "global.h"\nextern const u16 gIncbinIds[];\n'
                "void UseInc(int i) { GetStringFromIndex(gIncbinIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "INCBIN-backed message table"):
                validate_compiled_references(ctx_inc, target_count=3)

            # 4. Typedef-based automatic message-ID arrays are resolved via DWARF!
            src.write_text(
                '#include "global.h"\n'
                "typedef u16 MessageId;\n"
                "void TypedefLocal(int i) {\n"
                "    const MessageId ids[2] = { 1, 99 };\n"
                "    GetStringFromIndex(ids[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 5. Side-effecting subscript `ids[i++]` cannot claim sentinel exemption!
            src.write_text(
                '#include "global.h"\n'
                "void SideEffectSub(int i) {\n"
                "    const u16 ids[3] = { 1, 99, 1 };\n"
                "    if (ids[i++] != 99) { GetStringFromIndex(ids[i++]); }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 6. Unsupported arithmetic expression over finite table (`ids[i] * 2`) fails closed!
            src.write_text(
                '#include "global.h"\n'
                "void TableMul(int i) {\n"
                "    const u16 ids[2] = { 1, 2 };\n"
                "    GetStringFromIndex(ids[i] * 2);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression.*ids"):
                validate_compiled_references(ctx, target_count=3)

    def test_pr530_round11_drawbox_popup_signed_char_incdec_call_guard_and_partial_init_zeros(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = work / "probe_r11.c"
            ctx = _write_context(
                work / "ctx_r11.json",
                [_unit_dict(self.compiler, logical_source="src/probe_r11.c", source_path=src,
                            object_path=work / "probe_r11.o", extra_flags=("-O0", "-g2"))],
            )

            # 1. DrawBoxDialogueText(x, y, msg) validates msg and registers special_transform_targets!
            src.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "void DrawBoxDialogueText(int x, int y, int msg);\n"
                "void CallDrawBoxBad(void) { DrawBoxDialogueText(0, 0, 99); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)
            src.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "void DrawBoxDialogueText(int x, int y, int msg);\n"
                "void CallDrawBoxOk(void) { DrawBoxDialogueText(0, 0, 1); }\n",
                encoding="ascii",
            )
            _, summary = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, summary["special_transform_targets"])

            # 2. struct PopupInstruction POPUP_MSG(99) is validated; non-MSG opcodes (POPUP_SOUND(99)) ignored!
            src.write_text(
                '#include "global.h"\n#include "popup.h"\n'
                "const struct PopupInstruction gPopOk[] = { POPUP_SOUND(99), POPUP_MSG(1), POPUP_END };\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)
            src.write_text(
                '#include "global.h"\n#include "popup.h"\n'
                "const struct PopupInstruction gPopBad[] = { POPUP_MSG(99), POPUP_END };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 3. Plain `char` signedness follows -fsigned-char vs default (-funsigned-char)!
            src.write_text(
                '#include "global.h"\n'
                "const u16 gIds[1] = { 255 };\n"
                "void PlainCharCast(int i) { GetStringFromIndex((char)gIds[i]); }\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=256)  # ARM default: unsigned char -> 255 OK
            ctx_signed = _write_context(
                work / "ctx_r11_signed.json",
                [_unit_dict(self.compiler, logical_source="src/probe_r11.c", source_path=src,
                            object_path=work / "probe_r11_s.o",
                            extra_flags=("-O0", "-g2", "-fsigned-char"))],
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_signed, target_count=256)  # -fsigned-char -> -1 FAIL!

            # 4. ++gIds[1] / gIds[1] += 1 marks mutable table unresolved and fails closed!
            src.write_text(
                '#include "global.h"\n'
                "u16 gIncIds[2] = { 1, 2 };\n"
                "void IncTable(int i) { ++gIncIds[1]; GetStringFromIndex(gIncIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant write"):
                validate_compiled_references(ctx, target_count=3)

            # 5. Intervening potentially mutating call invalidates sentinel exemption!
            src.write_text(
                '#include "global.h"\n'
                "void Mutate(void);\n"
                "u16 gCallIds[2] = { 1, 99 };\n"
                "void GuardCall(int i) {\n"
                "    if (gCallIds[i] != 99) { Mutate(); GetStringFromIndex(gCallIds[i]); }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 6. Partially initialized automatic array preserves implicit zero element!
            src.write_text(
                '#include "global.h"\n'
                "void PartialZero(int i) {\n"
                "    const s16 ids[2] = { -1 };\n"
                "    GetStringFromIndex(ids[i] + 1);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=1)

    def test_pr530_round12_helpbox_mid_typedef_casts_multidim_signed_char_aliases_and_static_binding(self):
        """PR #530 Round-12: HelpBoxInfo.mid, typedef/unknown casts, multidim writes, explicit signed char, aliases, and static ELF binding."""
        with tempfile.TemporaryDirectory(prefix="pr530-r12-") as tmp:
            work = Path(tmp)
            src = work / "probe_r12.c"
            src_other = work / "other_r12.c"

            def _make_ctx(extra_flags=(), include_other=False):
                units = [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/probe_r12.c",
                        source_path=src,
                        object_path=work / "probe_r12.o",
                        extra_flags=("-O0", "-g2", *extra_flags),
                    )
                ]
                if include_other:
                    units.append(
                        _unit_dict(
                            self.compiler,
                            logical_source="src/other_r12.c",
                            source_path=src_other,
                            object_path=work / "other_r12.o",
                            extra_flags=("-O0", "-g2", *extra_flags),
                        )
                    )
                return _write_context(work / "ctx_r12.json", units)

            ctx = _make_ctx()

            # 1. HelpBoxInfo.mid registered as both retained reference and special-transform consumer!
            src.write_text(
                '#include "global.h"\n'
                '#include "statscreen.h"\n'
                "const struct HelpBoxInfo gBadHelpBox = { .mid = 4 };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=4)
            src.write_text(
                '#include "global.h"\n'
                '#include "statscreen.h"\n'
                "const struct HelpBoxInfo gGoodHelpBox = { .mid = 2 };\n",
                encoding="ascii",
            )
            _, summary_hb = validate_compiled_references(ctx, target_count=4)
            self.assertIn(2, summary_hb["special_transform_targets"])

            # 2a. Typedef signed-char cast resolved via DWARF rejects (Tiny)255 == -1!
            src.write_text(
                '#include "global.h"\n'
                "typedef signed char Tiny;\n"
                "const u16 gCastIds[] = { 255 };\n"
                "void BadTinyCast(int i) { GetStringFromIndex((Tiny)gCastIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=256)

            # 2b. Unresolved unknown cast fails closed instead of silently dropping the cast!
            from scripts.localization.game_catalog.compiled_inputs import _parse_tree_original
            refs = _parse_tree_original(
                ";; Function UnknownCast\n{\n  GetStringFromIndex ((MysteryType) gCastIds[i]);\n}\n"
            )[2]
            self.assertTrue(any(r.get("unresolved_expr") for r in refs))

            # 3. Multidimensional plain writes (both constant and dynamic) caught!
            src.write_text(
                '#include "global.h"\n'
                "u16 gMat[1][2] = { { 1, 2 } };\n"
                "void WriteMat(int i) { gMat[0][1] = 99; GetStringFromIndex(gMat[0][i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 4a. Explicit `signed char` string initializer preserves signedness on unsigned-char ARM!
            src.write_text(
                '#include "global.h"\n'
                'void SignedCharStr(int i) { signed char ids[1] = "\\377"; GetStringFromIndex(ids[i]); }\n',
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=256)

            # 4b. Explicit `unsigned char` string initializer stays unsigned under -fsigned-char!
            ctx_sc = _make_ctx(extra_flags=("-fsigned-char",))
            src.write_text(
                '#include "global.h"\n'
                'void UnsignedCharStr(int i) { unsigned char ids[1] = "\\377"; GetStringFromIndex(ids[i]); }\n',
                encoding="ascii",
            )
            validate_compiled_references(ctx_sc, target_count=256)

            # 5. Pointer alias of mutable table fails closed, while const table passes!
            ctx = _make_ctx()
            src.write_text(
                '#include "global.h"\n'
                "u16 gAliasIds[2] = { 1, 2 };\n"
                "void MutateViaAlias(int i) {\n"
                "    u16 *p = gAliasIds;\n"
                "    p[1] = 99;\n"
                "    GetStringFromIndex(gAliasIds[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant write"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "void ReadConstPtr(const u16 *p);\n"
                "const u16 gRoIds[2] = { 1, 2 };\n"
                "void PassConst(int i) { ReadConstPtr(gRoIds); GetStringFromIndex(gRoIds[i]); }\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 6. Unit A's `static` written table (without text consumers) never poisons Unit B's unrelated global!
            ctx_two = _make_ctx(include_other=True)
            src_other.write_text(
                '#include "global.h"\n'
                "static u16 gShared[2] = { 0, 0 };\n"
                "void TouchPrivate(int idx, u16 v) { gShared[idx] = v; }\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "u16 gShared[2] = { 1, 2 };\n"
                "void UsePublic(int i) { GetStringFromIndex(gShared[i]); }\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx_two, target_count=3)

    def test_pr530_round13_incbin_typed_data_init_alias_shop_offsets_helpbox_zero_and_sentinel_slots(self):
        """PR #530 Round-13: INCBIN EventScr/structs, file-scope ptr-init aliases, mutable shop offsets, HelpBoxInfo.mid==0, and DISPLAYFACE sentinel slots."""
        with tempfile.TemporaryDirectory(prefix="pr530-r13-") as tmp:
            work = Path(tmp)
            src = work / "probe_r13.c"
            ctx = _write_context(
                work / "ctx_r13.json",
                [_unit_dict(
                    self.compiler,
                    logical_source="src/probe_r13.c",
                    source_path=src,
                    object_path=work / "probe_r13.o",
                    extra_flags=("-O0", "-g2"),
                )],
            )

            unit_inc = _unit_dict(
                self.compiler,
                logical_source="src/probe_r13.c",
                source_path=src,
                object_path=work / "probe_r13.o",
                extra_flags=("-O0", "-g2"),
            )
            unit_inc["preprocessor_argv"] = ["dummy-preproc"]
            ctx_inc = _write_context(work / "ctx_r13_inc.json", [unit_inc])

            # 1. INCBIN-backed EventScr fails closed (never silently observed as {0})!
            src.write_text(
                '#include "global.h"\n'
                '#include "event.h"\n'
                'const EventScr gIncbinEvt[] = INCBIN_U32("nonexistent.bin");\n',
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "INCBIN-backed EventScr"):
                validate_compiled_references(ctx_inc, target_count=4)

            # 1b. INCBIN-backed retained-ID struct fails closed!
            src.write_text(
                '#include "global.h"\n'
                '#include "statscreen.h"\n'
                'const struct HelpBoxInfo gIncbinHb[] = INCBIN_U32("nonexistent.bin");\n',
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "INCBIN-backed retained-struct"):
                validate_compiled_references(ctx_inc, target_count=4)

            # 2. File-scope pointer initializer alias of mutable table fails closed!
            src.write_text(
                '#include "global.h"\n'
                "u16 gDataEscIds[2] = { 1, 2 };\n"
                "u16 *gAliasPtr = gDataEscIds;\n"
                "void UseEscaped(int i) { gAliasPtr[1] = 99; GetStringFromIndex(gDataEscIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant write"):
                validate_compiled_references(ctx, target_count=3)

            # 2b. Static file-scope pointer initializer alias also fails closed via STT_SECTION reloc!
            src.write_text(
                '#include "global.h"\n'
                "static u16 sDataEscIds[2] = { 1, 2 };\n"
                "static u16 *sAliasPtr = sDataEscIds;\n"
                "void UseStaticEscaped(int i) { sAliasPtr[1] = 99; GetStringFromIndex(sDataEscIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant write"):
                validate_compiled_references(ctx, target_count=3)

            # 3. Mutable shop offset table writes are resolved across both direct and array shop calls!
            src.write_text(
                '#include "global.h"\n'
                "u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "void StartShopDialogue(int baseMsgId, struct Proc *proc);\n"
                "void BadShopWrite(struct Proc *p) {\n"
                "    gShopDialogueOffsetLut[2] = 99;\n"
                "    StartShopDialogue(1, p);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=4)

            # 4. HelpBoxInfo.mid == 0 is included in special_transform_targets!
            src.write_text(
                '#include "global.h"\n'
                '#include "statscreen.h"\n'
                "const struct HelpBoxInfo gZeroMidHelpBox = { .mid = 0 };\n",
                encoding="ascii",
            )
            _, summary_zero = validate_compiled_references(ctx, target_count=4)
            self.assertIn(0, summary_zero["special_transform_targets"])

            # 5. EvtDisplayFace(9, -2) sentinel face-removal still validates speaker slot 0..7!
            src.write_text(
                '#include "global.h"\n'
                '#include "event.h"\n'
                '#include "eventscript.h"\n'
                "const EventScr gBadSlotRemove[] = {\n"
                "    EvtDisplayFace(9, -2)\n"
                "    EvtReturn\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "DISPLAYFACE speaker slot 9"):
                validate_compiled_references(ctx, target_count=4)

    def test_pr530_round14_prep_rtext_attr_incbin_byte_struct_arr_call_slots_aliased_idx_and_partial_write(self):
        """PR #530 Round-14: SetPrepScreenMenuItem arg4 transform, attributed INCBIN, byte struct arrays, CALL slot propagation, aliased sentinel index, and partial write preserving unresolved."""
        with tempfile.TemporaryDirectory(prefix="pr530-r14-") as tmp:
            work = Path(tmp)
            src = work / "probe_r14.c"
            ctx = _write_context(
                work / "ctx_r14.json",
                [_unit_dict(
                    self.compiler,
                    logical_source="src/probe_r14.c",
                    source_path=src,
                    object_path=work / "probe_r14.o",
                    extra_flags=("-O0", "-g2"),
                )],
            )

            # 1. SetPrepScreenMenuItem arg4 (help message) added to special_transform_targets, NOT arg3 (label)!
            src.write_text(
                '#include "global.h"\n'
                "void SetPrepScreenMenuItem(int idx, void (*onIdle)(void), int color, int msgLabel, int msgHelp);\n"
                "void SetupMenu(int i) {\n"
                "    const u16 helps[2] = { 2, 3 };\n"
                "    SetPrepScreenMenuItem(0, 0, 0, 1, helps[i]);\n"
                "}\n",
                encoding="ascii",
            )
            _, summary = validate_compiled_references(ctx, target_count=4)
            self.assertNotIn(1, summary["special_transform_targets"])
            self.assertIn(2, summary["special_transform_targets"])
            self.assertIn(3, summary["special_transform_targets"])

            # 2. Attributed INCBIN declaration (aligned(4) after declarator) still tracked as INCBIN-backed!
            unit_inc = _unit_dict(
                self.compiler,
                logical_source="src/probe_r14.c",
                source_path=src,
                object_path=work / "probe_r14.o",
                extra_flags=("-O0", "-g2"),
            )
            unit_inc["preprocessor_argv"] = ["dummy-preproc"]
            ctx_inc = _write_context(work / "ctx_r14_inc.json", [unit_inc])
            src.write_text(
                '#include "global.h"\n'
                'const u16 gAttrIds[] __attribute__((aligned(4))) = INCBIN_U16("ids.bin");\n'
                "void UseAttr(int i) { GetStringFromIndex(gAttrIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "INCBIN-backed message table gAttrIds"):
                validate_compiled_references(ctx_inc, target_count=4)

            # 3. Byte-sized arrays in registered message struct fields (both retained and local) validated!
            src.write_text(
                '#include "global.h"\n'
                "struct ByteMsgRow { u8 msgId[2]; };\n"
                "const struct ByteMsgRow gByteRow = { { 1, 99 } };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)
            src.write_text(
                '#include "global.h"\n'
                "struct ByteMsgRow { u8 msgId[2]; };\n"
                "void LocalByteRow(void) { struct ByteMsgRow r = { { 1, 99 } }; (void)r; }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 4. SVAL(2, 99); CALL(NoOp); TEXTSHOW(-1) preserves slot 2 across CALL and rejects 99!
            src.write_text(
                '#include "global.h"\n'
                '#include "event.h"\n'
                '#include "eventscript.h"\n'
                "const EventScr gNoOp[] = { EvtReturn };\n"
                "const EventScr gCaller[] = {\n"
                "    EvtSetSlot(2, 99)\n"
                "    EvtCall(gNoOp)\n"
                "    EvtTextShow(0xFFFF)\n"
                "    EvtReturn\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=4)

            # 5. Escaped index variable (`int *p = &i; *p = 1;`) disables sentinel exemption!
            src.write_text(
                '#include "global.h"\n'
                "void AliasedIdx(int i) {\n"
                "    const u16 ids[2] = { 1, 99 };\n"
                "    int *p = &i;\n"
                "    if (ids[i] != 99) { *p = 1; GetStringFromIndex(ids[i]); }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 6. Partial constant write does NOT clear unresolved initializer state!
            src.write_text(
                '#include "global.h"\n'
                "void PartialUnresolved(int i, u16 dyn) {\n"
                "    u16 ids[2] = { 1, dyn };\n"
                "    ids[0] = 1;\n"
                "    GetStringFromIndex(ids[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant initializer"):
                validate_compiled_references(ctx, target_count=3)

    def test_pr530_round15_call_conditional_preserve_callee_reads_and_deferred_cont_transforms(self):
        """PR #530 Round-15: conditional-write callee preserves incoming slot, callee reads caller slot, and deferred CALL IDs join continuations & special_transform_targets."""
        with tempfile.TemporaryDirectory(prefix="pr530-r15-") as tmp:
            work = Path(tmp)
            src = work / "probe_r15.c"
            src_ext = work / "ext_r15.c"
            ctx = _write_context(
                work / "ctx_r15.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/probe_r15.c",
                        source_path=src,
                        object_path=work / "probe_r15.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/ext_r15.c",
                        source_path=src_ext,
                        object_path=work / "ext_r15.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n'
                "const EventScr gExtNoOp[] = { EvtReturn };\n",
                encoding="ascii",
            )

            # 1. Conditional write in callee preserves incoming slot 2 = 99 on the non-writing path!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gCondChild[] = {\n"
                "    BEQ(1, 0, 0xC)\n"
                "    SVAL(2, 1)\n"
                "    LABEL(1)\n"
                "    ENDA\n"
                "};\n"
                "const EventScr gCondCaller[] = {\n"
                "    SVAL(2, 99)\n"
                "    CALL(gCondChild)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 2. Callee reading incoming caller slot (`SVAL(2, 99); CALL(Show);`) rejects dangling 99!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gShowSlot2[] = {\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    ENDA\n"
                "};\n"
                "const EventScr gCallShow[] = {\n"
                "    SVAL(2, 99)\n"
                "    CALL(gShowSlot2)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 3. Deferred cross-unit CALL slot ID joins BOTH continuation models AND special_transform_targets!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gExtNoOp[];\n"
                "const EventScr gBoxAfterExtCall[] = {\n"
                "    SVAL(2, 1)\n"
                "    CALL(gExtNoOp)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    TEXTCONT\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts, summary = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, summary["special_transform_targets"])
            self.assertIn(1, conts)
            self.assertTrue(any(m.continuation_count == 1 and int(m.text_mode) == 3 for m in conts[1]))

            # 4 (Round-16). Caller TUTORIALTEXTBOXSTART propagates text_mode into callee Show AND callee mode returns to caller!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gShowOne[] = { TEXTSHOW(1) REMA ENDA };\n"
                "const EventScr gSetBoxMode[] = { TUTORIALTEXTBOXSTART ENDA };\n"
                "const EventScr gModeCaller[] = {\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    CALL(gShowOne)\n"
                "    CALL(gSetBoxMode)\n"
                "    TEXTSHOW(2)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            _, summary_mode = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, summary_mode["special_transform_targets"])
            self.assertIn(2, summary_mode["special_transform_targets"])

            # 5 (Round-16). DISPLAYFACE(0, -1) after CALL(NoOp) validates byte-sized portrait ID (u8)0x01FE == 0x00FE!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gExtNoOp[];\n"
                "const EventScr gFaceAfterCall[] = {\n"
                "    SVAL(2, 0x01FE)\n"
                "    CALL(gExtNoOp)\n"
                "    EvtDisplayFace(0, -1)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x00FE.*not an active portrait"):
                validate_compiled_references(
                    ctx, target_count=3, valid_portrait_ids=frozenset((1, 2))
                )

            # 6 (Round-16). Nested unconditional setter `Parent = { CALL(SetSlot2To1); ENDA }`
            # replaces incoming slot 2 = 99 with valid ID 1 so valid caller PASSES!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gSetter[] = { SVAL(2, 1) ENDA };\n"
                "const EventScr gParent[] = { CALL(gSetter) ENDA };\n"
                "const EventScr gValidNested[] = {\n"
                "    SVAL(2, 99)\n"
                "    CALL(gParent)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 7 (Round-17). Static helper relocated via STT_SECTION + addend (.rodata+N) still resolves CALL!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static const EventScr sPad[] = { NoFade ENDA };\n"
                "static const EventScr sStaticShow[] = { TEXTSHOW(0xFFFF) REMA ENDA };\n"
                "const EventScr gStaticCaller[] = {\n"
                "    CALL(sPad)\n"
                "    SVAL(2, 99)\n"
                "    CALL(sStaticShow)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 8 (Round-17). Transitive local replay root (`Caller -> static Bridge -> ExtShow`) catches dangling ID 99!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gExtShow[] = { TEXTSHOW(0xFFFF) REMA ENDA };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gExtShow[];\n"
                "static const EventScr sBridge[] = { CALL(gExtShow) ENDA };\n"
                "const EventScr gTransitiveCaller[] = {\n"
                "    SVAL(2, 99)\n"
                "    CALL(sBridge)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 9 (Round-17). Exported global wrapper calling private local setter propagates slot & mode across units!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static const EventScr sPrivateSet[] = { TUTORIALTEXTBOXSTART SVAL(2, 99) ENDA };\n"
                "const EventScr gGlobalWrap[] = { CALL(sPrivateSet) ENDA };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gGlobalWrap[];\n"
                "const EventScr gCallWrap[] = {\n"
                "    CALL(gGlobalWrap)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 10 (Round-17). Private `static Show` with an external CALL never shadows another unit's global `Show`!
            src_third = work / "third_r17.c"
            ctx_three = _write_context(
                work / "ctx_r17_three.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/ext_r15.c",
                        source_path=src_ext,
                        object_path=work / "ext_r15.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/probe_r15.c",
                        source_path=src,
                        object_path=work / "probe_r15.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/third_r17.c",
                        source_path=src_third,
                        object_path=work / "third_r17.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )
            # Unit 0 defines external `gSharedShow` that sets dangling 99 and `gExtNoOp`.
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gExtNoOp[] = { NoFade ENDA };\n"
                "const EventScr gSharedShow[] = { SVAL(2, 99) ENDA };\n",
                encoding="ascii",
            )
            # Unit 1 defines a PRIVATE `static gSharedShow` with an external CALL (so it is exported locally),
            # placed AFTER Unit 0 in observation order — must NOT overwrite global `gSharedShow`!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gExtNoOp[];\n"
                "static const EventScr gSharedShow[] = { CALL(gExtNoOp) SVAL(2, 1) ENDA };\n"
                "const EventScr gUsePrivate[] = { CALL(gSharedShow) TEXTSHOW(0xFFFF) ENDA };\n",
                encoding="ascii",
            )
            # Unit 2 calls external `gSharedShow` -> must resolve to Unit 0's global (99) and FAIL!
            src_third.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gSharedShow[];\n"
                "const EventScr gUseGlobal[] = { CALL(gSharedShow) TEXTSHOW(0xFFFF) ENDA };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_three, target_count=3)

            # 11 (Round-17). Debug `-g3` builds emit `#define INCBIN_U8(...) __FE8_INCBIN_STUB__({0})`
            # in `-E` output; directive lines must be ignored so real debug INCBIN units pass cleanly!
            unit_g3 = _unit_dict(
                self.compiler,
                logical_source="src/probe_r15.c",
                source_path=src,
                object_path=work / "probe_r15.o",
                extra_flags=("-Og", "-g3"),
            )
            unit_g3["preprocessor_argv"] = ["dummy-preproc"]
            ctx_g3 = _write_context(work / "ctx_g3_incbin.json", [unit_g3])
            src.write_text(
                '#include "global.h"\n'
                'const u8 gGfxBlob[] = INCBIN_U8("foo.4bpp");\n',
                encoding="ascii",
            )
            validate_compiled_references(ctx_g3, target_count=3)

            # 12 (Round-18). EventScr_TextShowWithFadeIn and EventScr_SetBackground preserve slots 2 & 3!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n'
                "const EventScr gExtNoOp[] = { EvtReturn };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr EventScr_TextShowWithFadeIn[];\n"
                "const EventScr gPreserveSlot2[] = {\n"
                "    SVAL(2, 99)\n"
                "    CALL(EventScr_TextShowWithFadeIn)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr EventScr_SetBackground[];\n"
                "extern const EventScr Event_TextWithBG[];\n"
                "const EventScr gPreserveSlot3[] = {\n"
                "    SVAL(3, 99)\n"
                "    CALL(EventScr_SetBackground)\n"
                "    CALL(Event_TextWithBG)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 13 (Round-18). Opcode 0x0B (EvtEnqueueCallDirectly) does NOT clear slot 2!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gExtNoOp[];\n"
                "const EventScr gEnqueuePreservesSlot[] = {\n"
                "    SVAL(2, 99)\n"
                "    EvtEnqueueCallDirectly(gExtNoOp)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 14 (Round-18). Call-only helper (`TEXTSHOW(1); ENDA`) continued in caller (`TEXTCONT; REMA`)
            # produces ONLY continuation_count == 1 (no spurious standalone 0-continuation requirement)!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gStartHelper[] = { TEXTSHOW(1) ENDA };\n"
                "const EventScr gContinueCaller[] = {\n"
                "    CALL(gStartHelper)\n"
                "    TEXTCONT\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_call, _ = validate_compiled_references(ctx, target_count=3)
            self.assertEqual({m.continuation_count for m in conts_call[1]}, {1})

            # Cross-unit call-only helper also validates ONLY in caller context!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gExtStartHelper[] = { TEXTSHOW(2) ENDA };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gExtStartHelper[];\n"
                "const EventScr gCrossContinueCaller[] = {\n"
                "    CALL(gExtStartHelper)\n"
                "    TEXTCONT\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_xcall, _ = validate_compiled_references(ctx, target_count=3)
            self.assertEqual({m.continuation_count for m in conts_xcall[2]}, {1})

            # 15 (Round-18). Expansion-UI MenuItemDef entries (ExpansionMapMenuItem_Draw) hold
            # ExpansionMsgId values, not gameplay MSG_* indices, so ID 99 passes a 3-target catalog!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n'
                "const EventScr gExtNoOp[] = { EvtReturn };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "uimenu.h"\n'
                "int ExpansionMapMenuItem_Draw(struct MenuProc *m, struct MenuItemProc *item);\n"
                "const struct MenuItemDef gExpMenu[] = {\n"
                "    { .nameMsgId = 99, .helpMsgId = 99, .onDraw = ExpansionMapMenuItem_Draw },\n"
                "    { 0 }\n"
                "};\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 16 (Round-19). CALL with nonzero relocation entry offset (`gHelper + 2`) skips
            # the leading `SVAL(2, 1)` instruction and consumes caller's dangling slot 2 = 99!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gOffsetHelper[] = {\n"
                "    SVAL(2, 1)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n"
                "const EventScr gOffsetCaller[] = {\n"
                "    SVAL(2, 99)\n"
                "    CALL(gOffsetHelper + 2)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 17 (Round-19). Array-valued struct field `helpMsgId[1] = { 1 }` is recorded in
            # `special_transform_targets` despite its indexed display name `helpMsgId[0]`!
            src.write_text(
                '#include "global.h"\n'
                "struct HelpArrRow { u16 helpMsgId[2]; };\n"
                "const struct HelpArrRow gHelpArr = { .helpMsgId = { 1, 2 } };\n",
                encoding="ascii",
            )
            _, summary_arr = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, summary_arr["special_transform_targets"])
            self.assertIn(2, summary_arr["special_transform_targets"])

            # 18 (Round-20). Constant slot-op propagation (`SVAL(3,99); SVAL(2,0); SADD(2,3,2); TEXTSHOW(-1)`)!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gSlotOpDangling[] = {\n"
                "    SVAL(3, 99)\n"
                "    SVAL(2, 0)\n"
                "    SADD(2, 3, 2)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 19 (Round-20). Selected compiled helper body overrides stock name summary:
            # replacing EventScr_SetBackground with `SVAL(2, 99); ENDA` MUST catch 99!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr EventScr_SetBackground[] = { SVAL(2, 99) ENDA };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr EventScr_SetBackground[];\n"
                "const EventScr gCallCustomBg[] = {\n"
                "    SVAL(2, 1)\n"
                "    CALL(EventScr_SetBackground)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 20 (Round-20). Pointer/parameter ExpansionMsgId receiver `p->msgId = 99` is excluded!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n'
                "const EventScr gExtNoOp[] = { EvtReturn };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "typedef u16 ExpansionMsgId;\n"
                "struct ExpUiRow { ExpansionMsgId msgId; };\n"
                "static struct ExpUiRow *gExpRowPtr;\n"
                "void SetExpParam(struct ExpUiRow *p) { p->msgId = 99; gExpRowPtr->msgId = 99; }\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 21 (Round-20). Unit C's non-CALL reference to its own `static gCrossShow` never blocks
            # suppression of Unit A's external call-only `gCrossShow` continued in Unit B!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gCrossShow[] = { TEXTSHOW(1) ENDA };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gCrossShow[];\n"
                "const EventScr gCrossCaller[] = { CALL(gCrossShow) TEXTCONT REMA ENDA };\n",
                encoding="ascii",
            )
            src_third.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static const EventScr gCrossShow[] = { TEXTSHOW(2) REMA ENDA };\n"
                "const void *const gTakePrivShow = gCrossShow;\n",
                encoding="ascii",
            )
            conts_iso, _ = validate_compiled_references(ctx_three, target_count=3)
            self.assertEqual({m.continuation_count for m in conts_iso[1]}, {1})

            # 22 (Round-21). Slots B, C, and D propagate constant values into TEXTSHOW(-1),
            # while check opcodes invalidate EVT_SLOT_C!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n'
                "const EventScr gExtNoOp[] = { EvtReturn };\n",
                encoding="ascii",
            )
            for slot_macro in ("EVT_SLOT_B", "EVT_SLOT_C", "EVT_SLOT_D"):
                src.write_text(
                    '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                    "const EventScr gHighSlotDangling[] = {\n"
                    f"    SVAL({slot_macro}, 99)\n"
                    f"    SADD(2, {slot_macro}, 0)\n"
                    "    TEXTSHOW(0xFFFF)\n"
                    "    REMA\n"
                    "    ENDA\n"
                    "};\n",
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                    validate_compiled_references(ctx, target_count=3)

            # Check opcode (0x33 CHECK_ALIVE) invalidates EVT_SLOT_C so prior 99 is NOT falsely blamed!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gCheckClobbersSlotC[] = {\n"
                "    SVAL(EVT_SLOT_C, 99)\n"
                "    CHECK_ALIVE(1)\n"
                "    SADD(2, EVT_SLOT_C, 0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 23 (Round-21). Five acyclic branches setting slot 2 to 1, 2, 3, 4, and 99
            # before a shared TEXTSHOW(-1) preserve ALL five values and reject 99!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gFiveBranches[] = {\n"
                "    SVAL(2, 1)\n"
                "    BEQ(10, 0, 0xC)\n"
                "    SVAL(2, 2)\n"
                "    BEQ(10, 0, 0xC)\n"
                "    SVAL(2, 3)\n"
                "    BEQ(10, 0, 0xC)\n"
                "    SVAL(2, 4)\n"
                "    BEQ(10, 0, 0xC)\n"
                "    SVAL(2, 99)\n"
                "LABEL(10)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=5)

            # 24 (Round-21). Unbounded loop incrementing slot 2 fails closed when widened!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gWidenedLoop[] = {\n"
                "    SVAL(1, 1)\n"
                "    SVAL(2, 1)\n"
                "LABEL(0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    SADD(2, 2, 1)\n"
                "    BNE(0, 0, 0xC)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "widened across loop bound"):
                validate_compiled_references(ctx, target_count=300)

            # 25 (Round-22). Resolved high message ID 0x8001 produces continuation + special_transform_targets!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gHighResolved[] = {\n"
                "    SVAL(2, 0x8001)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    TEXTCONT\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_hi, summary_hi = validate_compiled_references(ctx, target_count=0x8002)
            self.assertIn(0x8001, conts_hi)
            self.assertEqual({m.continuation_count for m in conts_hi[0x8001]}, {1})
            self.assertIn(0x8001, summary_hi["special_transform_targets"])

            # 26 (Round-22). Event1B_TEXTSHOW masks slot 2 to unsigned 16-bit (`0x10001` -> `1`),
            # and Event3A_DisplayPopup converts slot 2 to signed 16-bit (`0x10001` -> `1`, `0x8001` -> `-32767`)!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gNarrowValid[] = {\n"
                "    SVAL(2, 0x10001)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    NOTIFY(0xFFFF, 0)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_n, _ = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, conts_n)

            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gPopupSignedNeg[] = {\n"
                "    SVAL(2, 0x8001)\n"
                "    NOTIFY(0xFFFF, 0)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=0x8002)

            # 27 (Round-22). Call-only bridge helper reaching external CALL (`Caller -> Bridge -> Ext`)
            # suppresses Bridge's standalone replay so only continuation_count == {1} is emitted!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gExtLeaf[] = { TEXTSHOW(1) ENDA };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gExtLeaf[];\n"
                "const EventScr gMidBridge[] = { CALL(gExtLeaf) ENDA };\n",
                encoding="ascii",
            )
            src_third.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gMidBridge[];\n"
                "const EventScr gTopCaller[] = { CALL(gMidBridge) TEXTCONT REMA ENDA };\n",
                encoding="ascii",
            )
            conts_chain, _ = validate_compiled_references(ctx_three, target_count=3)
            self.assertEqual({m.continuation_count for m in conts_chain[1]}, {1})

            # 28 (Round-23). Cached .textobs.json is invalidated on source edit, compiler-flag
            # change, or newer included header so stale observations never admit dangling IDs!
            from scripts.localization.game_catalog.compiled_inputs import (
                observation_path_for_unit,
                write_unit_observation,
            )
            obs_dir = work / "obs_cache"
            hdr_file = work / "stale_hdr.h"
            hdr_file.write_text("#define STALE_MSG_ID 1\n", encoding="ascii")
            src.write_text(
                '#include "global.h"\n'
                f'#include "{hdr_file}"\n'
                "#ifdef FORCE_BAD_MSG\n"
                "void ProbeCache(void) { GetStringFromIndex(99); }\n"
                "#else\n"
                "void ProbeCache(void) { GetStringFromIndex(STALE_MSG_ID); }\n"
                "#endif\n",
                encoding="ascii",
            )
            cache_unit = _unit_dict(
                self.compiler,
                logical_source="src/probe_r15.c",
                source_path=src,
                object_path=work / "probe_r15.o",
                extra_flags=("-O0", "-g2"),
            )
            ctx_cache = _write_context(work / "ctx_cache.json", [cache_unit])
            obs_path = observation_path_for_unit(cache_unit, observations_dir=obs_dir)
            dep_path = Path(str(obs_path)[: -len(".textobs.json")] + ".textobs.d")
            write_unit_observation(
                cache_unit,
                source_root=ROOT,
                output_path=obs_path,
                depfile_path=dep_path,
            )
            validate_compiled_references(ctx_cache, target_count=3, observations_dir=obs_dir)

            # (a) Compiler flag change (-DFORCE_BAD_MSG) invalidates cached observation!
            flag_unit = _unit_dict(
                self.compiler,
                logical_source="src/probe_r15.c",
                source_path=src,
                object_path=work / "probe_r15.o",
                extra_flags=("-O0", "-g2", "-DFORCE_BAD_MSG"),
            )
            ctx_flag = _write_context(work / "ctx_cache_flag.json", [flag_unit])
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_flag, target_count=3, observations_dir=obs_dir)

            # (b) Included header edit (newer mtime than obs_path) invalidates cached observation!
            hdr_file.write_text("#define STALE_MSG_ID 99\n", encoding="ascii")
            obs_mtime_ns = obs_path.stat().st_mtime_ns
            os.utime(hdr_file, ns=(obs_mtime_ns + 2_000_000_000, obs_mtime_ns + 2_000_000_000))
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_cache, target_count=3, observations_dir=obs_dir)

            # (c) Direct source file edit invalidates cached observation via source_sha256!
            hdr_file.write_text("#define STALE_MSG_ID 1\n", encoding="ascii")
            os.utime(hdr_file, ns=(obs_mtime_ns - 1_000_000_000, obs_mtime_ns - 1_000_000_000))
            src.write_text(
                '#include "global.h"\nvoid ProbeCache(void) { GetStringFromIndex(99); }\n',
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_cache, target_count=3, observations_dir=obs_dir)

            # 29 (Round-24). (a) `-MP` depfile phony targets (`hdr:`) do NOT prevent cache reuse
            # through `collect_compiled_observations`, (b) `--use-preprocessed` observations match
            # their preprocessed input cleanly and preserve preprocessing mode on refresh, and
            # (c) indexed retained-field writes `rows[i].msgId = 99` and `row.msgId[i] = 99` fail!
            from unittest import mock as _mock
            from scripts.localization.game_catalog import compiled_inputs as _ci

            src.write_text(
                '#include "global.h"\n'
                f'#include "{hdr_file}"\n'
                "void ProbeCacheOk(void) { GetStringFromIndex(STALE_MSG_ID); }\n",
                encoding="ascii",
            )
            write_unit_observation(
                cache_unit,
                source_root=ROOT,
                output_path=obs_path,
                depfile_path=dep_path,
            )
            self.assertIn(f"{hdr_file}:", dep_path.read_text(encoding="utf-8"))
            with _mock.patch.object(
                _ci, "observe_compile_unit", side_effect=AssertionError("must reuse fresh cache")
            ):
                _, reused_obs = _ci.collect_compiled_observations(
                    ctx_cache, observations_dir=obs_dir
                )
                self.assertEqual(len(reused_obs), 1)

            # (b) --use-preprocessed observation cache hit + refresh preserves use_preprocessed=True!
            pre_src = work / "pre_data.c"
            pre_in = work / "pre_data.pre.c"
            pre_src.write_text(
                '#include "global.h"\n'
                "const u8 gPrePayload[] = { 1, 2, 3, 4 };\n",
                encoding="ascii",
            )
            pre_in.write_text(
                '#include "global.h"\n'
                "const u8 gPrePayload[4] = { 1, 2, 3, 4 };\n"
                "_Static_assert(sizeof(gPrePayload) == 4, \"real preprocessed size\");\n",
                encoding="ascii",
            )
            pre_unit = _unit_dict(
                self.compiler,
                logical_source="src/pre_data.c",
                source_path=pre_src,
                object_path=work / "pre_data.o",
                extra_flags=("-O0", "-g2"),
            )
            pre_unit["compiler_input"] = str(pre_in)
            pre_unit["compiler_argv"] = [
                str(pre_in) if tok == str(pre_src) else tok
                for tok in pre_unit["compiler_argv"]
            ]
            pre_unit["preprocessor_argv"] = ["tools/preproc/preproc", str(pre_src)]
            ctx_pre = _write_context(work / "ctx_pre.json", [pre_unit])
            pre_obs_path = observation_path_for_unit(pre_unit, observations_dir=obs_dir)
            pre_dep_path = Path(str(pre_obs_path)[: -len(".textobs.json")] + ".textobs.d")
            write_unit_observation(
                pre_unit,
                source_root=ROOT,
                output_path=pre_obs_path,
                depfile_path=pre_dep_path,
                use_preprocessed=True,
            )
            with _mock.patch.object(
                _ci, "observe_compile_unit", side_effect=AssertionError("must reuse preprocessed cache")
            ):
                _, reused_pre = _ci.collect_compiled_observations(
                    ctx_pre, observations_dir=obs_dir
                )
                self.assertEqual(len(reused_pre), 1)
                self.assertTrue(reused_pre[0]["use_preprocessed"])
            # Modifying preprocessed input invalidates cache and refreshes WITH use_preprocessed=True!
            pre_in.write_text(
                '#include "global.h"\n'
                "const u8 gPrePayload[4] = { 5, 6, 7, 8 };\n"
                "_Static_assert(sizeof(gPrePayload) == 4, \"real preprocessed size\");\n",
                encoding="ascii",
            )
            _, refreshed_pre = _ci.collect_compiled_observations(
                ctx_pre, observations_dir=obs_dir
            )
            self.assertTrue(refreshed_pre[0]["use_preprocessed"])

            # (c) Indexed retained-field assignments `rows[i].msgId = 99` and `row.msgId[i] = 99`
            #     are caught, while excluded non-message structs remain unaffected!
            src.write_text(
                '#include "global.h"\n'
                "struct MsgRow { u16 msgId; };\n"
                "void WriteIndexedRow(int i) {\n"
                "    struct MsgRow rows[2] = { { 1 }, { 1 } };\n"
                "    rows[i].msgId = 99;\n"
                "    GetStringFromIndex(rows[i].msgId);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "struct MsgArrRow { u16 msgId[2]; };\n"
                "void WriteIndexedField(int i) {\n"
                "    struct MsgArrRow row = { { 1, 1 } };\n"
                "    row.msgId[i] = 99;\n"
                "    GetStringFromIndex(row.msgId[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # Negative control: non-integer msgId field (const char *) and valid in-range indexed write pass!
            src.write_text(
                '#include "global.h"\n'
                "struct PtrMsgRow { const char *msgId; };\n"
                "struct ValidMsgRow { u16 msgId; };\n"
                "void WriteValidIdx(int i) {\n"
                "    struct PtrMsgRow ptrs[2] = { { 0 }, { 0 } };\n"
                "    struct ValidMsgRow rows[2] = { { 1 }, { 1 } };\n"
                "    ptrs[i].msgId = (const char *)99;\n"
                "    rows[i].msgId = 2;\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 30 (Round-25). (a) Whole-aggregate compound-literal assignments
            # (`row = (struct MsgRow){99}`, `rows[i] = (const MsgRowT){99}`, anonymous typedefs)
            # are admitted via GCC's `D.<id>` temporary initializers, while non-message aggregates pass;
            # (b) a missing `.textobs.d` depfile is treated as a cache miss so header edits cannot bypass admission!
            src.write_text(
                '#include "global.h"\n'
                "struct MsgRow { u16 msgId; };\n"
                "void ReplaceAggregate(void) {\n"
                "    struct MsgRow row = { 1 };\n"
                "    row = (struct MsgRow){ 99 };\n"
                "    GetStringFromIndex(row.msgId);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "typedef struct { u16 msgId; } AnonMsgRow;\n"
                "void ReplaceAnonAggregate(int i) {\n"
                "    AnonMsgRow rows[2] = { { 1 }, { 1 } };\n"
                "    rows[i] = (const AnonMsgRow){ .msgId = 99 };\n"
                "    GetStringFromIndex(rows[i].msgId);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "struct PtrAggRow { const char *msgId; };\n"
                "void ReplacePtrAggregate(void) {\n"
                "    struct PtrAggRow r = { 0 };\n"
                "    r = (struct PtrAggRow){ (const char *)99 };\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # (b) Observation written WITHOUT a sibling `.textobs.d` depfile is NOT reused after header edit!
            hdr_file.write_text("#define STALE_MSG_ID 1\n", encoding="ascii")
            src.write_text(
                '#include "global.h"\n'
                f'#include "{hdr_file}"\n'
                "void ProbeNoDep(void) { GetStringFromIndex(STALE_MSG_ID); }\n",
                encoding="ascii",
            )
            if dep_path.exists():
                dep_path.unlink()
            write_unit_observation(
                cache_unit,
                source_root=ROOT,
                output_path=obs_path,
                depfile_path=None,
            )
            self.assertFalse(dep_path.exists())
            hdr_file.write_text("#define STALE_MSG_ID 99\n", encoding="ascii")
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx_cache, target_count=3, observations_dir=obs_dir)

            # 31 (Round-26). (a) Duplicate LABEL(1) jumps to the FIRST occurrence matching Event09_Goto,
            # (b) world-map opcodes (WM_SETCAM) preserve EVT_SLOT_C, (c) recursive and over-depth CALLs
            # fail closed, and (d) literal & slot-resolved TEXTSHOW(0) preserve the active continuation!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n'
                "const EventScr gExtNoOp[] = { EvtReturn };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gDupLabel[] = {\n"
                "    GOTO(1)\n"
                "    LABEL(1)\n"
                "    TEXTSHOW(99)\n"
                "    ENDA\n"
                "    LABEL(1)\n"
                "    TEXTSHOW(1)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gWmPreservesSlotC[] = {\n"
                "    SVAL(EVT_SLOT_C, 99)\n"
                "    WM_SETCAM(0, 0)\n"
                "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gRecCall[] = { CALL(gRecCall) ENDA };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "recursive CALL"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gD9[] = { TEXTSHOW(1) REMA ENDA };\n"
                "const EventScr gD8[] = { CALL(gD9) ENDA };\n"
                "const EventScr gD7[] = { CALL(gD8) ENDA };\n"
                "const EventScr gD6[] = { CALL(gD7) ENDA };\n"
                "const EventScr gD5[] = { CALL(gD6) ENDA };\n"
                "const EventScr gD4[] = { CALL(gD5) ENDA };\n"
                "const EventScr gD3[] = { CALL(gD4) ENDA };\n"
                "const EventScr gD2[] = { CALL(gD3) ENDA };\n"
                "const EventScr gD1[] = { CALL(gD2) ENDA };\n"
                "const EventScr gD0[] = { CALL(gD1) ENDA };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "exceeded maximum call depth"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gZeroTextShowNoOp[] = {\n"
                "    TEXTSHOW(1)\n"
                "    TEXTSHOW(0)\n"
                "    TEXTCONT\n"
                "    REMA\n"
                "    TEXTSHOW(2)\n"
                "    SVAL(EVT_SLOT_2, 0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    TEXTCONT\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_z, _ = validate_compiled_references(ctx, target_count=3)
            self.assertEqual({m.continuation_count for m in conts_z[1]}, {1})
            self.assertEqual({m.continuation_count for m in conts_z[2]}, {1})

            # 32 (Round-27). CALL(helper + offset) starts Event09_Goto label search from the
            # CALL destination entry_pc (not array index 0), catching dangling ID 99 after entry!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gOffsetLabelHelper[] = {\n"
                "    LABEL(1)\n"
                "    TEXTSHOW(1)\n"
                "    ENDA\n"
                "    GOTO(1)\n"
                "    LABEL(1)\n"
                "    TEXTSHOW(99)\n"
                "    ENDA\n"
                "};\n"
                "const EventScr gOffsetLabelCaller[] = {\n"
                "    CALL(gOffsetLabelHelper + 3)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 33 (Round-28). (a) EvtGetCursorPosition (0x3C sub 0) invalidates stale slot C so a
            # subsequent branch cannot hide a reachable TEXTSHOW(99), and (b) REMOVEPORTRAITS (mode 1)
            # from mode 0 tears down active dialogue matching Event1A_TEXTSTART (continuation_count == 0)!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gCursorClearsSlotC[] = {\n"
                "    SVAL(EVT_SLOT_2, 1)\n"
                "    SVAL(EVT_SLOT_C, 1)\n"
                "    EvtGetCursorPosition\n"
                "    BEQ(1, EVT_SLOT_2, EVT_SLOT_C)\n"
                "    TEXTSHOW(99)\n"
                "    LABEL(1)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gRemovePortraitsEndsTalk[] = {\n"
                "    TEXTSHOW(1)\n"
                "    REMOVEPORTRAITS\n"
                "    TEXTCONT\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_rp, _ = validate_compiled_references(ctx, target_count=3)
            self.assertEqual({m.continuation_count for m in conts_rp[1]}, {0})

            # 34 (Round-29).
            # (a) File-scope integer message-ID bitfields (`unsigned msgId : 16;`) are decoded and rejected,
            # (b) 0x0B EvtEnqueueCallDirectly propagates caller's final slot state into same-TU & cross-TU targets,
            # (c) Embedded MenuItemDef inside an outer struct forwards rel_map so ExpansionMapMenuItem_Draw is skipped,
            # (d) Non-message branch slot (`SVAL(4, 1); BNE(1, 4, 0)`) enters live_set and skips unreachable TEXTCONT,
            # (e) Native English-only admission validates portraits against active portrait_registry.json
            #     without pinning the FE8J remap hash (modifying mouth coordinates still succeeds)!
            src.write_text(
                '#include "global.h"\n'
                "struct BfRow { unsigned msgId : 16; };\n"
                "const struct BfRow gBfRow = { 99 };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Cross-TU 0x0B EvtEnqueueCallDirectly inherits slot 2 = 99!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gQueuedShow[] = { TEXTSHOW(0xFFFF) REMA ENDA };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gQueuedShow[];\n"
                "const EventScr gEnqCaller[] = {\n"
                "    SVAL(EVT_SLOT_2, 99)\n"
                "    EvtEnqueueCallDirectly(gQueuedShow)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (c) Nested MenuItemDef with ExpansionMapMenuItem_Draw forwards rel_map and skips ID 99!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n'
                "const EventScr gExtNoOp[] = { EvtReturn };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "uimenu.h"\n'
                "int ExpansionMapMenuItem_Draw(struct MenuProc *m, struct MenuItemProc *item);\n"
                "struct MenuWrapper { struct MenuItemDef row; };\n"
                "const struct MenuWrapper gWrappedExpMenu = {\n"
                "    .row = { .nameMsgId = 99, .helpMsgId = 99, .onDraw = ExpansionMapMenuItem_Draw },\n"
                "};\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # (d) Branch on slot 4 skips unreachable TEXTCONT so continuation_count == {0}!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gSlot4BranchSkip[] = {\n"
                "    SVAL(4, 1)\n"
                "    TEXTSHOW(1)\n"
                "    BNE(1, 4, 0)\n"
                "    TEXTCONT\n"
                "    LABEL(1)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_s4, _ = validate_compiled_references(ctx, target_count=3)
            self.assertEqual({m.continuation_count for m in conts_s4[1]}, {0})

            # (e) Native English admission succeeds when portrait_registry.json mouth coordinates change
            #     (no dependency on FE8J remap table's pinned portrait-registry SHA-256)!
            from scripts.localization.game_catalog.build import admit_english_catalog
            en_root = work / "en_custom_reg"
            (en_root / "assets").mkdir(parents=True)
            reg_doc = json.loads((ROOT / "assets/portrait_registry.json").read_text(encoding="utf-8"))
            reg_doc["entries"][0]["mouthX"] = 99
            (en_root / "assets/portrait_registry.json").write_text(
                json.dumps(reg_doc), encoding="utf-8"
            )
            en_defs = en_root / "defs.txt"
            en_defs.write_text("[X] = 0x00\n[LoadFace] = 0x10\n[FID_Eirika] = 0x02, 0x01\n", encoding="ascii")
            en_hdr = en_root / "msg.h"
            en_hdr.write_text("#define MSG_000 0x0000\n#define MSG_001 0x0001\n#define MSG_COUNT 0x0002\n", encoding="ascii")
            en_txt = en_root / "texts.txt"
            en_txt.write_text("## MSG_000\n[X]\n## MSG_001\n[LoadFace][FID_Eirika]Hi[X]\n", encoding="ascii")
            en_rep = admit_english_catalog(
                english_texts_path=en_txt,
                english_definitions_path=en_defs,
                target_header_path=en_hdr,
                portrait_root_path=en_root,
                event_root_path=en_root,
            )
            self.assertEqual(en_rep["target_count"], 2)

            # 16 (Round-30):
            # (a) Duplicate 0x0B EvtEnqueueCallDirectly calls preserve multiplicity (4922723667)!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static const EventScr gIncAndShow[] = {\n"
                "    SVAL(1, 1)\n"
                "    SADD(2, 2, 1)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n"
                "const EventScr gDupQueueCaller[] = {\n"
                "    SVAL(2, 97)\n"
                "    EvtEnqueueCallDirectly(gIncAndShow)\n"
                "    EvtEnqueueCallDirectly(gIncAndShow)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=99)

            # (b) 5th..16th queued scripts are preserved and checked (16-entry FIFO, 4922723667)!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static const EventScr gNoOpQ[] = { ENDA };\n"
                "static const EventScr gFifthBad[] = { TEXTSHOW(99) REMA ENDA };\n"
                "const EventScr gFiveQueuedCaller[] = {\n"
                "    EvtEnqueueCallDirectly(gNoOpQ)\n"
                "    EvtEnqueueCallDirectly(gNoOpQ)\n"
                "    EvtEnqueueCallDirectly(gNoOpQ)\n"
                "    EvtEnqueueCallDirectly(gNoOpQ)\n"
                "    EvtEnqueueCallDirectly(gFifthBad)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (c) Queued script resets active_mode/text_mode to TALK while preserving slots (4922723715)!
            from scripts.localization.game_catalog.control_streams import EventTextMode
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "static const EventScr gQueuedTalk[] = {\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n"
                "const EventScr gTutorialQueuesTalk[] = {\n"
                "    SVAL(2, 1)\n"
                "    TUTORIALTEXTBOXSTART\n"
                "    EvtEnqueueCallDirectly(gQueuedTalk)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_qt, _ = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, conts_qt)
            self.assertEqual({m.text_mode for m in conts_qt[1]}, {EventTextMode.TALK})

            # 17 (Round-31):
            # (a) Indirect pointer-arithmetic table read `*(gIds + i)` fails closed rather than
            #     silently omitting the finite table (4922885557), including `*(gIds + i) * 2`!
            src.write_text(
                '#include "global.h"\n'
                "static const u16 gPtrBadIds[2] = { 1, 99 };\n"
                "void ReadIndirectBad(int i) { GetStringFromIndex(*(gPtrBadIds + i)); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(
                CompiledInputError,
                r"(?:0x0063.*outside the active message set|unsupported expression.*gPtrBadIds)",
            ):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "static const u16 gPtrMulIds[2] = { 1, 2 };\n"
                "void ReadIndirectMul(int i) { GetStringFromIndex(*(gPtrMulIds + i) * 2); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Two functions each defining `static const EventScr script[]` must NOT overwrite
            #     each other in unit_event_ir (keyed by ELF symbol `script.0`/`script.1`, 4922885595)!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr *GetScriptA(void) {\n"
                "    static const EventScr script[] = { TEXTSHOW(99) REMA ENDA };\n"
                "    return script;\n"
                "}\n"
                "const EventScr *GetScriptB(void) {\n"
                "    static const EventScr script[] = { TEXTSHOW(1) REMA ENDA };\n"
                "    return script;\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 18 (Round-32):
            # (a) SDEQUEUE preserves known queued message IDs (4923049031)!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gDequeueBad[] = {\n"
                "    SVAL(EVT_SLOT_D, 0)\n"
                "    SVAL(EVT_SLOT_1, 99)\n"
                "    SAVETOQUEUE\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "0x0063.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gDequeueOk[] = {\n"
                "    SVAL(EVT_SLOT_D, 0)\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SAVETOQUEUE\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_dq, _ = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, conts_dq)

            # (b) Caller-local `static const gShopDialogueOffsetLut[] = { 0 }` must NOT hide
            #     the wrapper TU's real `{ 0, 1, 2 }` table for direct or table-derived shop calls (4923049071)!
            src_ext.write_text(
                '#include "global.h"\n'
                "static const u16 gShopDialogueOffsetLut[] = { 0, 1, 2 };\n"
                "void StartShopDialogue(int base, void *proc) {\n"
                "    (void)proc;\n"
                "    GetStringFromIndex(base + gShopDialogueOffsetLut[0]);\n"
                "}\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "extern void StartShopDialogue(int base, void *proc);\n"
                "static const u16 gShopDialogueOffsetLut[] = { 0 };\n"
                "void CallShopDirect(void) {\n"
                "    (void)gShopDialogueOffsetLut[0];\n"
                "    StartShopDialogue(2, 0);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "extern void StartShopDialogue(int base, void *proc);\n"
                "static const u16 gShopDialogueOffsetLut[] = { 0 };\n"
                "static const u16 gShopBases[] = { 2 };\n"
                "void CallShopTable(int i) {\n"
                "    (void)gShopDialogueOffsetLut[0];\n"
                "    StartShopDialogue(gShopBases[i], 0);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 19 (Round-33):
            # (a) Excluded typedef bitfield `ExpansionMsgId msgId : 16` is ignored without raising
            #     a malformed bitfield-layout error (4923201390)!
            src_ext.write_text('#include "global.h"\n', encoding="ascii")
            src.write_text(
                '#include "global.h"\n'
                "typedef u16 ExpansionMsgId;\n"
                "struct ExpBf { ExpansionMsgId msgId : 16; };\n"
                "const struct ExpBf gExpBf = { .msgId = 99 };\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # (b) ASMC + SDEQUEUE into a non-text slot preserves tagged unknown without TypeError (4923201444)!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void SomeNonTextAsmc(struct EventEngineProc *proc);\n"
                "const EventScr gDequeueUnused[] = {\n"
                "    ASMC(SomeNonTextAsmc)\n"
                "    SDEQUEUE(EVT_SLOT_1)\n"
                "    BNE(1, EVT_SLOT_1, EVT_SLOT_0)\n"
                "    LABEL(1)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)
            # And DISPLAYFACE(0xFFFF) consuming an unknown SDEQUEUE fails cleanly (no TypeError)!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern void SomeNonTextAsmc(struct EventEngineProc *proc);\n"
                "const EventScr gDequeueDisplayFace[] = {\n"
                "    ASMC(SomeNonTextAsmc)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    EvtDisplayFace(0, 0xFFFF)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unreconstructable queue mutation"):
                validate_compiled_references(ctx, target_count=3)

            # (c) Exact 10-byte playerName limit: 245 ASCII + [Tact][X] == 256B passes, 246B fails (4923201474)!
            from scripts.localization.game_catalog.control_streams import (
                ControlStreamError,
                validate_final_payload_storage,
            )
            validate_final_payload_storage(
                b"A" * 245 + b"\x80\x20\x00",
                source_name="tact-exact-256",
                max_storage_bytes=0x1000,
                english_native_buffers=True,
                force_tact_transform=True,
            )
            with self.assertRaisesRegex(ControlStreamError, r"exceed the 0x100-byte transform buffer"):
                validate_final_payload_storage(
                    b"A" * 246 + b"\x80\x20\x00",
                    source_name="tact-over-257",
                    max_storage_bytes=0x1000,
                    english_native_buffers=True,
                    force_tact_transform=True,
                )

            # 39 (Round-35). Cross-TU CALL to helper ending in ENDB (like EventScr_Ch14A_1 ->
            # EventScr_9EEB00 -> EventScr_EndAndResetTriggEvent) must defer external-CALL queue
            # unknown to cross-unit replay rather than failing single-unit observation on the
            # dead fallthrough LABEL, while an unresolved external CALL still fails cross-unit!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gExtTerminate[] = { ENDB };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gExtTerminate[];\n"
                "const EventScr gCrossEndbDequeue[] = {\n"
                "    SVAL(EVT_SLOT_D, 0)\n"
                "    SVAL(EVT_SLOT_1, 1)\n"
                "    SENQUEUE1\n"
                "    SVAL(EVT_SLOT_1, 2)\n"
                "    SENQUEUE1\n"
                "    BNE(1, EVT_SLOT_C, EVT_SLOT_0)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    EvtTextShow2(0xFFFF)\n"
                "    REMA\n"
                "    CALL(gExtTerminate)\n"
                "LABEL(1)\n"
                "    SDEQUEUE(EVT_SLOT_2)\n"
                "    EvtTextShow2(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            conts_endb, _ = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, conts_endb)
            # Negative control: genuinely missing external CALL still fails cross-unit!
            src_ext.write_text('#include "global.h"\n', encoding="ascii")
            with self.assertRaisesRegex(CompiledInputError, "unreconstructable queue mutation"):
                validate_compiled_references(ctx, target_count=3)

            # 40 (Round-36).
            # (a) Scoped DWARF cast typedefs: distinct function-local `typedef u16 MessageId` vs
            #     `typedef u8 MessageId` do NOT overwrite each other (4924131100)!
            src.write_text(
                '#include "global.h"\n'
                "static const int gScopedIds[1] = { 257 };\n"
                "void FnWideTypedef(int i) {\n"
                "    typedef u16 MessageId;\n"
                "    GetStringFromIndex((MessageId)gScopedIds[i]);\n"
                "}\n"
                "void FnNarrowTypedef(int i) {\n"
                "    typedef u8 MessageId;\n"
                "    GetStringFromIndex((MessageId)gScopedIds[i]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)
            _, _, scoped_refs, *_ = _ci._parse_tree_original(
                ";; Function FnA\n{\n  GetStringFromIndex ((MessageId) gIds[i]);\n}\n"
                ";; Function FnB\n{\n  GetStringFromIndex ((MessageId) gIds[i]);\n}\n"
                ";; Function FnAmbig\n{\n  GetStringFromIndex ((MessageId) gIds[i]);\n}\n",
                typedef_int_specs={
                    ("FnA", "MessageId"): (16, False),
                    ("FnB", "MessageId"): (8, False),
                    ("FnAmbig", "MessageId"): None,
                },
            )
            by_caller = {r["caller"]: r for r in scoped_refs}
            self.assertEqual(by_caller["FnA"].get("casts"), [[16, False]])
            self.assertEqual(by_caller["FnB"].get("casts"), [[8, False]])
            self.assertIn("unresolved_expr", by_caller["FnAmbig"])

            # (b) Local string-initialized `signed char msgId[1] = "\377"` emits -1 (REJECTED),
            #     while `unsigned char msgId[1] = "\377"` emits 255 (ACCEPTED for target_count=256) (4924131152)!
            src.write_text(
                '#include "global.h"\n'
                "struct SignedByteMsg { signed char msgId[1]; };\n"
                'void UseSignedStrInit(int i) { struct SignedByteMsg r = { .msgId = "\\377" }; GetStringFromIndex(r.msgId[i]); }\n',
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=256)

            src.write_text(
                '#include "global.h"\n'
                "struct UnsignedByteMsg { unsigned char msgId[1]; };\n"
                'void UseUnsignedStrInit(int i) { struct UnsignedByteMsg r = { .msgId = "\\377" }; GetStringFromIndex(r.msgId[i]); }\n',
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=256)

            # (c) Retained-field mutations (`++`, compound `+=`, nonliteral local-struct write)
            #     are rejected rather than validating only the initial value (4924131197)!
            for mut_stmt in ("row.msgId++;", "++row.msgId;", "row.msgId += 1;", "row.msgId = dyn;"):
                src.write_text(
                    '#include "global.h"\n'
                    "struct MutRow { u16 msgId; };\n"
                    "void MutateField(int dyn) {\n"
                    "    struct MutRow row = { .msgId = 2 };\n"
                    f"    {mut_stmt}\n"
                    "    GetStringFromIndex(row.msgId);\n"
                    "}\n",
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "unresolved mutation of retained message field"):
                    validate_compiled_references(ctx, target_count=3)

            # 33 (Round-38 — review 6344613962):
            # (a) Relocated SVAL targets in indirect CALL(-1) & ENQUEUE_CALL(-1) (4924330570):
            #     `SVAL(2, gSetter); CALL(-1); TEXTSHOW(-1)` rejects out-of-range 99 and accepts valid 2,
            #     both same-TU and cross-TU!
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gBadSetter[] = { SVAL(2, 99) ENDA };\n"
                "const EventScr gIndirectBad[] = { SVAL(2, gBadSetter) CALL(-1) TEXTSHOW(-1) TEXTEND REMA ENDA };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gGoodSetter[] = { SVAL(2, 2) ENDA };\n"
                "const EventScr gIndirectGood[] = { SVAL(2, gGoodSetter) CALL(-1) TEXTSHOW(-1) TEXTEND REMA ENDA };\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # Cross-TU indirect CALL(-1) + higher-order trampoline re-entrancy!
            src_ext.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gExtBadSetter[] = { SVAL(2, 99) ENDA };\n"
                "const EventScr gTrampoline[] = { CALL(-1) ENDA };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "extern const EventScr gExtBadSetter[];\n"
                "extern const EventScr gTrampoline[];\n"
                "const EventScr gCallerBad[] = { SVAL(2, gExtBadSetter) CALL(gTrampoline) TEXTSHOW(-1) TEXTEND REMA ENDA };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)
            src_ext.write_text('#include "global.h"\n', encoding="ascii")

            # (b) Finite-table provenance through scalar temporaries (`id = sIds[i]`) and pointer
            #     aliases (`p = sIds; fn(p[i])`), including shop-offset wrappers (4924330616):
            for bad_body in (
                "int id = sIds[i]; GetStringFromIndex(id);",
                "int id = sIds[i]; int id2 = id; GetStringFromIndex(id2);",
                "const u16 *p = sIds; GetStringFromIndex(p[i]);",
                "const u16 *p = &sIds[0]; GetStringFromIndex(p[i]);",
                "const u16 *p = i ? sIds : sGood; GetStringFromIndex(p[i]);",
            ):
                src.write_text(
                    '#include "global.h"\n'
                    "static const u16 sIds[2] = { 1, 99 };\n"
                    "static const u16 sGood[2] = { 1, 2 };\n"
                    f"void UseAliasBad(int i) {{ {bad_body} }}\n",
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                    validate_compiled_references(ctx, target_count=3)

            # Valid controls for scalar temporary & pointer alias!
            src.write_text(
                '#include "global.h"\n'
                "static const u16 sGood[2] = { 1, 2 };\n"
                "void UseAliasGood(int i) {\n"
                "    int id = sGood[i];\n"
                "    const u16 *p = sGood;\n"
                "    GetStringFromIndex(id);\n"
                "    GetStringFromIndex(p[i]);\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # Shop-offset validation through pointer alias & scalar temporary!
            for bad_shop in (
                "const u16 *p = sShopBases; StartShopDialogue(p[i], proc);",
                "int base = sShopBases[i]; StartShopDialogue(base, proc);",
            ):
                src.write_text(
                    '#include "global.h"\n#include "bmshop.h"\n'
                    "int CONST_DATA gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                    "static const u16 sShopBases[2] = { 0, 2 };\n"
                    f"void UseShopBad(int i, struct ProcShop *proc) {{ {bad_shop} }}\n",
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                    validate_compiled_references(ctx, target_count=4)  # 2 + 2 = 4 >= 4!

            src.write_text(
                '#include "global.h"\n#include "bmshop.h"\n'
                "int CONST_DATA gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "static const u16 sShopBases[2] = { 0, 1 };\n"
                "void UseShopGood(int i, struct ProcShop *proc) {\n"
                "    const u16 *p = sShopBases;\n"
                "    int base = sShopBases[i];\n"
                "    StartShopDialogue(p[i], proc);\n"
                "    StartShopDialogue(base, proc);\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=4)  # max 1 + 2 = 3 < 4

            # (c) Conditional & positional automatic struct initializers (4924412739):
            for bad_init in (
                "struct InitRow r = { .msgId = flag ? 1 : 99 };",
                "struct InitRow r = { flag ? 1 : 99 };",
            ):
                src.write_text(
                    '#include "global.h"\n'
                    "struct InitRow { u16 msgId; };\n"
                    f"void BadInit(int flag) {{ {bad_init} GetStringFromIndex(r.msgId); }}\n",
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                    validate_compiled_references(ctx, target_count=3)

            for unres_init in (
                "struct InitRow r = { .msgId = dyn };",
                "struct InitRow r = { dyn };",
            ):
                src.write_text(
                    '#include "global.h"\n'
                    "struct InitRow { u16 msgId; };\n"
                    f"void UnresInit(int dyn) {{ {unres_init} GetStringFromIndex(r.msgId); }}\n",
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "unresolved mutation of retained message field"):
                    validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "struct InitRow { u16 msgId; };\n"
                "void GoodInit(int flag) {\n"
                "    struct InitRow r1 = { .msgId = flag ? 1 : 2 };\n"
                "    struct InitRow r2 = { flag ? 1 : 2 };\n"
                "    GetStringFromIndex(r1.msgId + r2.msgId - r2.msgId);\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # (d) Finite-table field assignments `proc->mid = ids[i]` preserve both validation
            #     and special_transform_targets classification (4924412768):
            for bad_field_assign in (
                "u16 ids[2] = { 1, 99 }; proc->mid = ids[i];",
                "static const u16 sIds[2] = { 1, 99 }; const u16 *p = sIds; proc->mid = p[i];",
                "static const u16 sIds[2] = { 1, 99 }; int id = sIds[i]; proc->mid = id;",
            ):
                src.write_text(
                    '#include "global.h"\n#include "helpbox.h"\n'
                    f"void BadFieldTable(struct HelpBoxProc *proc, int i) {{ {bad_field_assign} }}\n",
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                    validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "helpbox.h"\n'
                "void GoodFieldTable(struct HelpBoxProc *proc, int i) {\n"
                "    u16 ids[2] = { 1, 2 };\n"
                "    proc->mid = ids[i];\n"
                "}\n",
                encoding="ascii",
            )
            _, model = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, model["special_transform_targets"])
            self.assertIn(2, model["special_transform_targets"])

            # 34 (Round-39 — review 6344983010):
            # (a) Stubbed INCBIN sizeof(blob) fails closed instead of admitting fabricated extent 1 (4924688417):
            unit_inc_sz = _unit_dict(
                self.compiler,
                logical_source="src/probe_r15.c",
                source_path=src,
                object_path=work / "probe_r15.o",
                extra_flags=("-O0", "-g2"),
            )
            unit_inc_sz["preprocessor_argv"] = ["dummy-preproc"]
            ctx_inc_sz = _write_context(work / "ctx_inc_sz.json", [unit_inc_sz])
            src.write_text(
                '#include "global.h"\n'
                'const u8 gBlob99[] = INCBIN_U8("99-byte.bin");\n'
                "void UseSizeofBlob(void) { GetStringFromIndex(sizeof(gBlob99)); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "sizeof/alignof over stubbed INCBIN"):
                validate_compiled_references(ctx_inc_sz, target_count=3)

            # (b) Pointer-alias reinterpretation (const u16[] -> const signed char *) fails closed (4924688470):
            src.write_text(
                '#include "global.h"\n'
                "static const u16 sWide[1] = { 255 };\n"
                "void ReinterpPtr(void) {\n"
                "    const signed char *p = (const signed char *)sWide;\n"
                "    GetStringFromIndex(p[0]);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "reinterpreted pointer alias"):
                validate_compiled_references(ctx, target_count=256)

            # (c) Plain scalar reassignment validates literal 99 AND fails closed on runtime overwrite (4924688499):
            src.write_text(
                '#include "global.h"\n'
                "static const u16 sOne[1] = { 1 };\n"
                "void ReassignLit(int i) {\n"
                "    int id = sOne[i];\n"
                "    id = 99;\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "static const u16 sOne[1] = { 1 };\n"
                "void ReassignDyn(int i, int dyn) {\n"
                "    int id = sOne[i];\n"
                "    id = dyn;\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "reassigned scalar"):
                validate_compiled_references(ctx, target_count=3)

            # (d) Successive scalar casts compose outermost-first (unsigned char -> signed char yields -1) (4924688538):
            src.write_text(
                '#include "global.h"\n'
                "static const u16 sCast255[1] = { 255 };\n"
                "void ChainCast(int i) {\n"
                "    unsigned char a = sCast255[i];\n"
                "    signed char b = a;\n"
                "    GetStringFromIndex(b);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=256)

            # (e) Sentinel guard on transformed scalar (`id = ids[i] + 1; if (id == 99) return;`)
            #     does NOT exempt raw 99 (which becomes 100) (4924688569):
            src.write_text(
                '#include "global.h"\n'
                "static const u16 sOffIds[2] = { 98, 99 };\n"
                "void GuardTransformed(int i) {\n"
                "    int id = sOffIds[i] + 1;\n"
                "    if (id == 99) return;\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=100)

            # (f) Sibling lexical scopes do NOT leak scalar or pointer provenance (4924688618):
            src.write_text(
                '#include "global.h"\n'
                "static const u16 sBad99[1] = { 99 };\n"
                "static const u16 sGood1[1] = { 1 };\n"
                "void SiblingScopes(int i) {\n"
                "    { int id = sBad99[i]; (void)id; }\n"
                "    { int id = sGood1[i]; GetStringFromIndex(id); }\n"
                "    { const u16 *p = sBad99; (void)p; }\n"
                "    { const u16 *p = sGood1; GetStringFromIndex(p[i]); }\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 35 (Round-40 — review 6345278730):
            # (a) `if (id == 99) { GetStringFromIndex(id); return; }` MUST NOT exclude 99 inside the equality branch (4924890927):
            src.write_text(
                '#include "global.h"\n'
                "static const u16 sEqIds[2] = { 1, 99 };\n"
                "void InsideEqBranch(int i) {\n"
                "    int id = sEqIds[i];\n"
                "    if (id == 99) { GetStringFromIndex(id); return; }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Reverse-ordered 10-step scalar copy chain converges to full fixed point (4924890995):
            src.write_text(
                '#include "global.h"\n'
                "static const u16 sChainIds[2] = { 1, 99 };\n"
                "void LongChain(int i, int k) {\n"
                "    int v0 = 0, v1 = 0, v2 = 0, v3 = 0, v4 = 0, v5 = 0, v6 = 0, v7 = 0, v8 = 0, v9 = 0, v10 = 0;\n"
                "    for (; k > 0; k--) {\n"
                "        v10 = v9; v9 = v8; v8 = v7; v7 = v6; v6 = v5;\n"
                "        v5 = v4; v4 = v3; v3 = v2; v2 = v1; v1 = v0;\n"
                "        v0 = sChainIds[i];\n"
                "    }\n"
                "    GetStringFromIndex(v10);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (c) Standalone literal-backed scalars (without table provenance) validate direct, shop, and field writes (4924891033):
            src.write_text(
                '#include "global.h"\n'
                "void StandaloneLitBad(void) { int id = 99; GetStringFromIndex(id); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "bmshop.h"\n'
                "int CONST_DATA gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "void StandaloneShopLitBad(struct ProcShop *proc) { int base = 2; StartShopDialogue(base, proc); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=4)

            src.write_text(
                '#include "global.h"\n'
                "struct LitFieldRow { u16 msgId; };\n"
                "void StandaloneFieldGood(void) {\n"
                "    int id = 1;\n"
                "    struct LitFieldRow row = { .msgId = 0 };\n"
                "    row.msgId = id;\n"
                "    GetStringFromIndex(row.msgId);\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "struct LitFieldRow { u16 msgId; };\n"
                "void StandaloneFieldBad(void) {\n"
                "    int id = 99;\n"
                "    struct LitFieldRow row = { .msgId = 0 };\n"
                "    row.msgId = id;\n"
                "    GetStringFromIndex(row.msgId);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 36 (Round-41 — review 6345516698):
            # (a) Scalar mutations and unresolved reassignments propagate through copies and fail
            #     closed on direct calls, shop bases, and fields rather than admitting stale values (4925050908):
            src.write_text(
                '#include "global.h"\n'
                "void MutatedLitCall(void) { int id = 2; ++id; GetStringFromIndex(id); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "static const u16 sMutTbl[1] = { 2 };\n"
                "void MutatedTableCopy(int i) {\n"
                "    int id = sMutTbl[i];\n"
                "    ++id;\n"
                "    int copy = id;\n"
                "    GetStringFromIndex(copy);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "void MutatedLitCopyAndArith(void) {\n"
                "    int id = 2;\n"
                "    int copy = id * 2;\n"
                "    GetStringFromIndex(copy);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "struct MutFieldRow { u16 msgId; };\n"
                "void MutatedLitField(struct MutFieldRow *row) {\n"
                "    int id = 2;\n"
                "    ++id;\n"
                "    row->msgId = id;\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved mutation"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Assignment-expression call operands validate their RHS or fail closed (4925050968):
            src.write_text(
                '#include "global.h"\n'
                "void AssignExprBad(void) { int id = 1; GetStringFromIndex(id = 99); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "void CompoundAssignExprBad(void) { int id = 2; GetStringFromIndex(id += 1); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "bmshop.h"\n'
                "int CONST_DATA gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "void AssignExprShopBad(struct ProcShop *proc) { int base = 0; StartShopDialogue(base = 2, proc); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=4)

            # (c) Unsupported arithmetic/bitwise expressions over literal-backed scalars fail closed (4925051025):
            src.write_text(
                '#include "global.h"\n'
                "void LitScalarArithBad(void) { int id = 99; GetStringFromIndex(id * 2); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n#include "bmshop.h"\n'
                "int CONST_DATA gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "void LitScalarShopArithBad(struct ProcShop *proc) { int base = 99; StartShopDialogue(base * 2, proc); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=4)

            src.write_text(
                '#include "global.h"\n'
                "void LitScalarBitnotBad(void) { int id = 1; GetStringFromIndex(~id); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            # 37 (Round-42 — review 6345839757):
            # (a) Relocated integer message fields fail closed rather than being silently omitted (4925308170):
            src.write_text(
                '#include "global.h"\n'
                "extern int gExternalSym;\n"
                "struct RelocMsgRow { u32 msgId; };\n"
                "const struct RelocMsgRow gRelocRow = { .msgId = (u32)&gExternalSym };\n"
                "void UseRelocRow(void) { GetStringFromIndex(gRelocRow.msgId); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved mutation"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Relocated elements in message-ID / field / shop-offset tables fail closed while
            #     unrelated integer tables with relocated addresses remain unaffected (4925308220):
            src.write_text(
                '#include "global.h"\n'
                "extern int gExternalSym;\n"
                "const u32 gRelocMsgIds[2] = { 1, (u32)&gExternalSym };\n"
                "void UseRelocIds(int i) { GetStringFromIndex(gRelocMsgIds[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "relocated address-valued"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "extern int gExternalSym;\n"
                "const u32 gUnrelatedAddrTable[2] = { 1, (u32)&gExternalSym };\n"
                "void UseGoodOnly(void) { GetStringFromIndex(1); }\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # (c) Nested assignment expressions inside calls/conditions update scalar provenance (4925308243):
            src.write_text(
                '#include "global.h"\n'
                "extern void ConsumeInt(int x);\n"
                "void NestedAssignBad(void) {\n"
                "    int id = 1;\n"
                "    ConsumeInt(id = 99);\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "extern void ConsumeInt(int x);\n"
                "extern int RuntimeId(void);\n"
                "void NestedAssignUnresolved(void) {\n"
                "    int id = 1;\n"
                "    ConsumeInt(id = RuntimeId());\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            # 38 (Round-43 — review 6345988015):
            # (a) Bitwise complement temporary (`int copy = ~id; GetStringFromIndex(copy);`) fails closed (4925424127):
            src.write_text(
                '#include "global.h"\n'
                "void BitnotTempBad(void) { int id = 1; int copy = ~id; GetStringFromIndex(copy); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Bitwise complement pointer-field assignment (`row->msgId = ~id;`) fails closed (4925424172):
            src.write_text(
                '#include "global.h"\n'
                "struct BitnotRow { u16 msgId; };\n"
                "void BitnotPtrFieldBad(struct BitnotRow *row) { int id = 1; row->msgId = ~id; }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved mutation"):
                validate_compiled_references(ctx, target_count=3)

            # 39 (Round-44 — review 6346080345):
            # (a) Indirect function-pointer calls (`callbacks[j]()`, `(*fp)()`) invalidate
            #     sentinel guards over global/aliased indices (4925498712):
            src.write_text(
                '#include "global.h"\n'
                "typedef void (*CbFn)(void);\n"
                "extern CbFn gCbs[2];\n"
                "extern int gGuardIdx;\n"
                "static const u16 sCbIds[2] = { 1, 99 };\n"
                "void IndirectCallMutatesIdx(int j) {\n"
                "    if (sCbIds[gGuardIdx] != 99) {\n"
                "        gCbs[j]();\n"
                "        GetStringFromIndex(sCbIds[gGuardIdx]);\n"
                "    }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Binary AND (`mask & id`) does NOT falsely flag `id` as address-escaped,
            #     while actual unary address-of (`&id`) DOES fail closed (4925498772):
            src.write_text(
                '#include "global.h"\n'
                "extern void ConsumeBits(int b);\n"
                "void BitwiseAndReadOk(int mask) {\n"
                "    int id = 1;\n"
                "    int bits = mask & id;\n"
                "    ConsumeBits(bits);\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "extern void MutateByPtr(int *p);\n"
                "void UnaryAddrOfBad(void) {\n"
                "    int id = 1;\n"
                "    MutateByPtr(&id);\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            # 40 (Round-45 — review 6348079076 / 4927077050):
            # Equality (`==`, `!=`), relational (`<`, `>`), and logical-negation (`!`)
            # expressions over known scalars fail closed in direct calls, temporaries,
            # and retained-field pointer assignments.
            src.write_text(
                '#include "global.h"\n'
                "void EqDirectBad(void) { int id = 0; GetStringFromIndex(id == 0); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=1)

            src.write_text(
                '#include "global.h"\n'
                "void NotDirectBad(void) { int id = 0; GetStringFromIndex(!id); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=1)

            src.write_text(
                '#include "global.h"\n'
                "void EqTempBad(void) { int id = 0; int copy = (id == 0); GetStringFromIndex(copy); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=1)

            src.write_text(
                '#include "global.h"\n'
                "void NotTempBad(void) { int id = 0; int copy = !id; GetStringFromIndex(copy); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=1)

            src.write_text(
                '#include "global.h"\n'
                "struct CmpRow { u16 msgId; };\n"
                "void EqPtrFieldBad(struct CmpRow *row) { int id = 0; row->msgId = (id == 0); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved mutation"):
                validate_compiled_references(ctx, target_count=1)

            src.write_text(
                '#include "global.h"\n'
                "struct CmpRow { u16 msgId; };\n"
                "void NotPtrFieldBad(struct CmpRow *row) { int id = 0; row->msgId = !id; }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved mutation"):
                validate_compiled_references(ctx, target_count=1)

            # 41 (Round-46 — review 6348531005):
            # (a) StartSaveMenuPopupHelpBox arg 2 validated as direct + special-transform consumer (4927398408):
            src.write_text(
                '#include "global.h"\n'
                "void StartSaveMenuPopupHelpBox(int x, int y, int msgId, ProcPtr parent);\n"
                "void BadSavePopup(ProcPtr p) { StartSaveMenuPopupHelpBox(0, 0, 99, p); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "void StartSaveMenuPopupHelpBox(int x, int y, int msgId, ProcPtr parent);\n"
                "void GoodSavePopup(ProcPtr p) { StartSaveMenuPopupHelpBox(0, 0, 2, p); }\n",
                encoding="ascii",
            )
            _, summary_sp = validate_compiled_references(ctx, target_count=3)
            self.assertIn(2, summary_sp["special_transform_targets"])

            # (b) Member-owned finite ID arrays (gBundle.ids[i], gRows[i].ids[j]) validated across
            #     direct calls, shop calls, and retained-field assignments (4927398506):
            src.write_text(
                '#include "global.h"\n'
                "const struct { u16 ids[2]; } gBundle = { { 1, 99 } };\n"
                "void BadMemberDirect(int i) { GetStringFromIndex(gBundle.ids[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "const struct { u16 ids[2]; } gBundle = { { 1, 99 } };\n"
                "struct MemberRow { u16 msgId; };\n"
                "void BadMemberField(struct MemberRow *row, int i) { row->msgId = gBundle.ids[i]; }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "const struct { u16 ids[2]; } gRows[1] = { { { 1, 99 } } };\n"
                "void BadArrOfStructMember(int i, int j) { GetStringFromIndex(gRows[i].ids[j]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (c) Flow-sensitive scalar reaching definitions: reassignment AFTER lookup does not
            #     falsely reject the earlier lookup, while reassignment BEFORE lookup or inside
            #     a shared loop still fails closed (4927398582):
            src.write_text(
                '#include "global.h"\n'
                "extern int RuntimeId(void);\n"
                "int ReassignAfterOk(void) {\n"
                "    int id = 1;\n"
                "    GetStringFromIndex(id);\n"
                "    id = RuntimeId();\n"
                "    return id;\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "extern int RuntimeId(void);\n"
                "int ReassignInLoopBad(int n) {\n"
                "    int id = 1;\n"
                "    int i;\n"
                "    for (i = 0; i < n; i++) {\n"
                "        GetStringFromIndex(id);\n"
                "        id = RuntimeId();\n"
                "    }\n"
                "    return id;\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "reassigned scalar id"):
                validate_compiled_references(ctx, target_count=3)

            # 42 (Round-47 — review 6348864121):
            # (a) Cross-unit exported byte-sized member array `struct { u8 ids[2]; } gByteBundle` validated (4927674996):
            src_ext.write_text(
                '#include "global.h"\n'
                "const struct { u8 ids[2]; } gByteBundle = { { 1, 99 } };\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "extern const struct { u8 ids[2]; } gByteBundle;\n"
                "void UseCrossUnitByteMember(int i) { GetStringFromIndex(gByteBundle.ids[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Full member path preserved on writes `gMutBundle.ids[0] = 99` and `gMutRows[0].ids[1] = 99` (4927675119):
            src_ext.write_text(
                '#include "global.h"\n'
                "struct { u16 ids[2]; } gMutBundle = { { 1, 2 } };\n"
                "void WriteMember(void) { gMutBundle.ids[0] = 99; }\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "extern struct { u16 ids[2]; } gMutBundle;\n"
                "void ReadMember(int i) { GetStringFromIndex(gMutBundle.ids[i]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src_ext.write_text(
                '#include "global.h"\n'
                "struct { u16 ids[2]; } gMutRows[1] = { { { 1, 2 } } };\n"
                "void WriteRowMember(void) { gMutRows[0].ids[1] = 99; }\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "extern struct { u16 ids[2]; } gMutRows[1];\n"
                "void ReadRowMember(int i, int j) { GetStringFromIndex(gMutRows[i].ids[j]); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (c) Unconditional overwrite kills earlier value (`int id = 99; id = 1; GetStringFromIndex(id);` passes)
            #     while conditional overwrite (`if (flag) id = 1;`) still rejects 99 (4927675199):
            src_ext.write_text(
                '#include "global.h"\n'
                "int gDummyR47 = 0;\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "void OverwriteKilledOk(void) {\n"
                "    int id = 99;\n"
                "    id = 1;\n"
                "    int copy = id;\n"
                "    GetStringFromIndex(id);\n"
                "    GetStringFromIndex(copy);\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "void ConditionalOverwriteBad(int flag) {\n"
                "    int id = 99;\n"
                "    if (flag)\n"
                "        id = 1;\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 43 (Round-48 — review 6349265192):
            # (a) Short-circuit && and || assignments do NOT kill earlier reaching IDs (4928009155):
            src.write_text(
                '#include "global.h"\n'
                "void ShortCircuitAndBad(int flag) {\n"
                "    int id = 99;\n"
                "    flag && (id = 1);\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "void ShortCircuitOrBad(int flag) {\n"
                "    int id = 99;\n"
                "    flag || (id = 1);\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Direct switch case entry after preceding statement preserves earlier ID 99 (4928009243):
            src.write_text(
                '#include "global.h"\n'
                "extern void Touch(void);\n"
                "void SwitchCaseDirectEntryBad(int flag) {\n"
                "    int id = 99;\n"
                "    switch (flag) {\n"
                "        case 0: Touch(); id = 1;\n"
                "        case 1: GetStringFromIndex(id); break;\n"
                "    }\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # 44 (Round-49 — review 6349559242 / 4928256078):
            # GetStringTextBox(GetStringFromIndex(id), &w, &h) runs StringInsertSpecialPrefixIfNeeded,
            # so message IDs passed directly or via a local pointer join special_transform_targets
            # and reject 845-byte + [Tact][X] payloads whose 10-byte tactician expansion exceeds 0x356!
            from scripts.localization.game_catalog.control_streams import (
                ControlStreamError,
                validate_final_payload_storage,
            )
            src.write_text(
                '#include "global.h"\n'
                "void GetStringTextBox(const char *str, int *w, int *h);\n"
                "void MeasureBox(int *w, int *h) {\n"
                "    GetStringTextBox(GetStringFromIndex(1), w, h);\n"
                "    const char *s = GetStringFromIndex(2);\n"
                "    GetStringTextBox(s, w, h);\n"
                "}\n",
                encoding="ascii",
            )
            _, summary_tb = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, summary_tb["special_transform_targets"])
            self.assertIn(2, summary_tb["special_transform_targets"])
            # 845 ASCII bytes + [Tact] (0x80 0x20) + NUL = 848 bytes raw; 10-byte Tact expands to 856 > 0x356 (854)!
            overflow_payload = (b"A" * 845) + b"\x80\x20\x00"
            self.assertEqual(len(overflow_payload), 848)
            with self.assertRaisesRegex(ControlStreamError, "0x356|854|exceeds|buffer"):
                validate_final_payload_storage(
                    overflow_payload,
                    source_name="GetStringTextBox target 0x0001",
                    max_storage_bytes=4000,
                    english_native_buffers=True,
                    native_english=True,
                    strict_opcodes=True,
                    force_special_transform=(1 in summary_tb["special_transform_targets"]),
                )

            # 45 (Round-50 — review 6349850680):
            # (a) Self-referential ternary arm preserves incoming provenance (4928492151):
            src.write_text(
                '#include "global.h"\n'
                "void SelfRefTernaryDangling(int flag) {\n"
                "    int id = 99;\n"
                "    id = flag ? 1 : id;\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # Control: unconditional overwrite after self-ref ternary DOES kill 99.
            src.write_text(
                '#include "global.h"\n'
                "void SelfRefTernaryOverwritten(int flag) {\n"
                "    int id = 99;\n"
                "    id = flag ? 1 : id;\n"
                "    id = 2;\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # (b) GetStringTextBox transforms the active GetStringFromIndex cache (4928492228):
            # Split call: `GetStringFromIndex(1); GetStringTextBox(NULL, w, h);` -> 1 in special_transform_targets.
            src.write_text(
                '#include "global.h"\n'
                "void GetStringTextBox(const char *str, int *w, int *h);\n"
                "void SplitCacheTransform(int *w, int *h) {\n"
                "    GetStringFromIndex(1);\n"
                "    GetStringTextBox(NULL, w, h);\n"
                "}\n",
                encoding="ascii",
            )
            _, summary_split = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, summary_split["special_transform_targets"])
            with self.assertRaisesRegex(ControlStreamError, "0x356|854|exceeds|buffer"):
                validate_final_payload_storage(
                    overflow_payload,
                    source_name="Split GetStringTextBox target 0x0001",
                    max_storage_bytes=4000,
                    english_native_buffers=True,
                    native_english=True,
                    strict_opcodes=True,
                    force_special_transform=(1 in summary_split["special_transform_targets"]),
                )

            # Overwritten-cache control: dominating `GetStringFromIndex(2)` replaces `1` before GetStringTextBox.
            src.write_text(
                '#include "global.h"\n'
                "void GetStringTextBox(const char *str, int *w, int *h);\n"
                "void OverwrittenCacheTransform(int *w, int *h) {\n"
                "    GetStringFromIndex(1);\n"
                "    GetStringFromIndex(2);\n"
                "    GetStringTextBox(NULL, w, h);\n"
                "}\n",
                encoding="ascii",
            )
            _, summary_over = validate_compiled_references(ctx, target_count=3)
            self.assertNotIn(1, summary_over["special_transform_targets"])
            self.assertIn(2, summary_over["special_transform_targets"])

            # (c) Arithmetic on retained message fields fails closed across direct, scalar, and shop calls (4928492302):
            src.write_text(
                '#include "global.h"\n'
                "struct MsgRow { u16 msgId; };\n"
                "void FieldArithDirect(void) {\n"
                "    struct MsgRow row = { .msgId = 2 };\n"
                "    GetStringFromIndex(row.msgId + 1);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "struct MsgRow { u16 msgId; };\n"
                "void FieldArithViaScalar(void) {\n"
                "    struct MsgRow row = { .msgId = 2 };\n"
                "    int id = row.msgId;\n"
                "    GetStringFromIndex(id + 1);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "struct MsgRow { u16 msgId; };\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void FieldArithShop(void *proc) {\n"
                "    struct MsgRow row = { .msgId = 2 };\n"
                "    StartShopDialogue(row.msgId + 1, proc);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            # 46 (Round-51 — review 6350203256):
            # (a) Slot-D queue length tracked both without SDEQUEUE and with SDEQUEUE across multiple pushes (4928776468):
            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gQueueLenNoDequeue[] = {\n"
                "    SVAL(0xD, 0)\n"
                "    SVAL(1, 1)\n"
                "    SENQUEUE1\n"
                "    SENQUEUE1\n"
                "    SADD(2, 0xD, 0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            # Queue length == 2 -> copied into slot 2; target_count=2 rejects dangling ID 2!
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=2)

            src.write_text(
                '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
                "const EventScr gQueueLenWithDequeue[] = {\n"
                "    SVAL(0xD, 0)\n"
                "    SVAL(1, 0)\n"
                "    SENQUEUE1\n"
                "    SENQUEUE1\n"
                "    SADD(2, 0xD, 0)\n"
                "    TEXTSHOW(0xFFFF)\n"
                "    REMA\n"
                "    SDEQUEUE(1)\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=2)

            # (b) Retained message field passed to StartShopDialogue validates base + gShopDialogueOffsetLut (4928776779):
            src.write_text(
                '#include "global.h"\n'
                "const u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "struct MsgRow { u16 msgId; };\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void ShopFromRetainedFieldBad(void *proc) {\n"
                "    struct MsgRow row = { .msgId = 2 };\n"
                "    StartShopDialogue(row.msgId, proc);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "const u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "struct MsgRow { u16 msgId; };\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void ShopFromRetainedFieldScalarBad(void *proc) {\n"
                "    struct MsgRow row = { .msgId = 2 };\n"
                "    int id = row.msgId;\n"
                "    StartShopDialogue(id, proc);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "const u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "struct MsgRow { u16 msgId; };\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void ShopFromRetainedFieldGood(void *proc) {\n"
                "    struct MsgRow row = { .msgId = 0 };\n"
                "    StartShopDialogue(row.msgId, proc);\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # (c) SetMsgTerminator strips trailing standalone 0x1F ([.]) before article/transform sizing (4928776932):
            from scripts.localization.game_catalog.control_streams import (
                ITEM_ARTICLE_INDEFINITE,
                expanded_replacement_length,
            )
            # 252 'A' + [.] (0x1F) + NUL -> normalized 253 bytes + "an " (3B) = 256 == 0x100 -> ADMITTED!
            item_252_term = (b"A" * 252) + b"\x1f\x00"
            self.assertEqual(
                expanded_replacement_length(item_252_term, source_name="item252", native_english=True),
                252,
            )
            validate_final_payload_storage(
                item_252_term,
                source_name="item252",
                max_storage_bytes=4000,
                english_native_buffers=True,
                native_english=True,
                strict_opcodes=True,
                item_article_kind=ITEM_ARTICLE_INDEFINITE,
            )
            # Negative control: 253 'A' + [.] + NUL -> normalized 254 + 3 = 257 > 256 -> REJECTED!
            item_253_term = (b"A" * 253) + b"\x1f\x00"
            with self.assertRaisesRegex(ControlStreamError, "0x100|256|exceed"):
                validate_final_payload_storage(
                    item_253_term,
                    source_name="item253",
                    max_storage_bytes=4000,
                    english_native_buffers=True,
                    native_english=True,
                    strict_opcodes=True,
                    item_article_kind=ITEM_ARTICLE_INDEFINITE,
                )

            # 47 (Round-52 — review 6350607275):
            # (a) Address-taken scalar `&id` stays escaped even after later `id = 1;` overwrite (4929057361):
            src.write_text(
                '#include "global.h"\n'
                "void EscapedAfterOverwriteBad(void) {\n"
                "    int id = 0;\n"
                "    int *p = &id;\n"
                "    id = 1;\n"
                "    *p = 99;\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "mutated scalar|unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Native replacement raw bound uses normalized post-SetMsgTerminator length (4929057456)
            # while separately retaining original pre-normalization decode length (4931796464):
            from scripts.localization.game_catalog.build import _replacement_bounds
            item_255_term = (b"R" * 255) + b"\x1f\x00"
            nat_decode, nat_raw, nat_exp = _replacement_bounds(
                [b"\x00", item_255_term],
                frozenset((1,)),
                source_prefix="English target",
                native_english=True,
                expand_tact=True,
            )
            self.assertEqual(nat_decode, 257)
            self.assertEqual(nat_raw, 256)
            self.assertEqual(nat_exp, 255)
            # Localized catalog retains raw encoded length (257) because it decodes directly into insertion buffer:
            loc_decode, loc_raw, _ = _replacement_bounds(
                [b"\x00", item_255_term],
                frozenset((1,)),
                source_prefix="Localized target",
                native_english=False,
                expand_tact=True,
            )
            self.assertEqual(loc_decode, 257)
            self.assertEqual(loc_raw, 257)

            # (c) Retained-field shop validation scopes to owning struct/object so unrelated UnrelatedRow{.msgId=2}
            # does not pollute valid ShopRow{.msgId=0} (4929057540):
            src.write_text(
                '#include "global.h"\n'
                "const u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "struct ShopRow { u16 msgId; };\n"
                "struct UnrelatedRow { u16 msgId; };\n"
                "const struct UnrelatedRow gOtherRow = { .msgId = 2 };\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void ShopScopedClean(void *proc) {\n"
                "    struct ShopRow row = { .msgId = 0 };\n"
                "    StartShopDialogue(row.msgId, proc);\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 48 (Round-53 — review 6351062491):
            # (a) Unknown item_index (e.g. runtime field write) uses worst-case 5-byte Juna Fruit prefix (4929397996):
            from scripts.localization.game_catalog.control_streams import ITEM_ARTICLE_JUNA_FRUIT
            src.write_text(
                '#include "global.h"\n#include "bmitem.h"\n#include "constants/items.h"\n'
                "extern struct ItemData gItemData[];\n"
                "void SetJunaName(void) { gItemData[ITEM_JUNAFRUIT].nameTextId = 1; }\n",
                encoding="ascii",
            )
            _, summary_juna = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(summary_juna["item_article_kinds"].get("0x0001"), ITEM_ARTICLE_JUNA_FRUIT)
            # 251 consonant bytes + NUL = 252B; with 5-byte "Some " -> 257 > 256 (0x100) -> REJECTED!
            with self.assertRaisesRegex(ControlStreamError, "0x100|256|exceed"):
                validate_final_payload_storage(
                    (b"B" * 251) + b"\x00",
                    source_name="unknown_item_index_juna",
                    max_storage_bytes=4000,
                    english_native_buffers=True,
                    native_english=True,
                    strict_opcodes=True,
                    item_article_kind=summary_juna["item_article_kinds"].get("0x0001"),
                )

            # (b) Narrowing casts on retained-field reads `(s8)gRow.msgId` (direct & via scalar) fail closed (4929398075):
            src.write_text(
                '#include "global.h"\n'
                "struct CastRow { u16 msgId; };\n"
                "const struct CastRow gCastRow = { .msgId = 255 };\n"
                "void CastFieldDirectBad(void) { GetStringFromIndex((s8)gCastRow.msgId); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=256)

            src.write_text(
                '#include "global.h"\n'
                "struct CastRow { u16 msgId; };\n"
                "const struct CastRow gCastRow = { .msgId = 255 };\n"
                "void CastFieldScalarBad(void) {\n"
                "    int id = (s8)gCastRow.msgId;\n"
                "    int id2 = id;\n"
                "    GetStringFromIndex(id2);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=256)

            # (c) Cross-unit scalar global message IDs (e.g. gMid_Lv) are observed and validated (4929398130):
            src_ext.write_text(
                '#include "global.h"\n'
                "const int gMid_TestGlobal = 3;\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "extern const int gMid_TestGlobal;\n"
                "void ReadGlobalScalarBad(void) { GetStringFromIndex(gMid_TestGlobal); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)
            # Valid control: within active set passes!
            src_ext.write_text(
                '#include "global.h"\n'
                "const int gMid_TestGlobal = 2;\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # 49 (Round-54 — review 6351430173):
            # (a) Mutable scalar global written by a selected setter catches dangling ID 99 and non-const writes (4929698889):
            src_ext.write_text(
                '#include "global.h"\n'
                "int gSelectedId = 1;\n"
                "void SetSelectedIdBad(void) { gSelectedId = 99; }\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "extern int gSelectedId;\n"
                "void UseSelectedId(void) { GetStringFromIndex(gSelectedId); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src_ext.write_text(
                '#include "global.h"\n'
                "int gSelectedId = 1;\n"
                "void SetSelectedIdRuntime(int v) { gSelectedId = v; }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant write"):
                validate_compiled_references(ctx, target_count=3)

            # (b) Scalar global passed to StartHelpBox enters special_transform_targets (4929698968):
            src_ext.write_text(
                '#include "global.h"\n'
                "const int gHelpMidGlobal = 1;\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "extern const int gHelpMidGlobal;\n"
                "void StartHelpBox(int x, int y, int mid, void *proc);\n"
                "void OpenHelpFromScalarGlobal(void *proc) { StartHelpBox(0, 0, gHelpMidGlobal, proc); }\n",
                encoding="ascii",
            )
            _, summary_hb_sg = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, summary_hb_sg["special_transform_targets"])

            # (c) Table-derived ItemData.nameTextId assignment applies worst-case Juna Fruit article prefix (4929699047):
            src_ext.write_text('#include "global.h"\nconst int gDummyExt = 0;\n', encoding="ascii")
            src.write_text(
                '#include "global.h"\n#include "bmitem.h"\n#include "constants/items.h"\n'
                "extern struct ItemData gItemData[];\n"
                "const u16 gNameIds[2] = { 1, 2 };\n"
                "void SetJunaNameFromTable(int i) { gItemData[ITEM_JUNAFRUIT].nameTextId = gNameIds[i]; }\n",
                encoding="ascii",
            )
            _, summary_juna_tbl = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(summary_juna_tbl["item_article_kinds"].get("0x0001"), ITEM_ARTICLE_JUNA_FRUIT)
            self.assertEqual(summary_juna_tbl["item_article_kinds"].get("0x0002"), ITEM_ARTICLE_JUNA_FRUIT)

            # (d) Round-55 (4929968549): retained-field reads (direct AND scalar aliases) preserve
            #     consumer provenance into special_transform_targets & conditional_special_transform_targets:
            src.write_text(
                '#include "global.h"\n'
                "struct CustomMsgRow { int msgId; };\n"
                "struct CustomMsgRow gRow = { 0 };\n"
                "struct CustomMsgRow gRow2 = { 0 };\n"
                "void StartHelpBox(int x, int y, int mid, void *proc);\n"
                "void InitRow(void) { gRow.msgId = 1; gRow2.msgId = 2; }\n"
                "void OpenHelpDirectAndAlias(void *proc) {\n"
                "    int aliased = gRow2.msgId;\n"
                "    StartHelpBox(0, 0, gRow.msgId, proc);\n"
                "    StartHelpBox(0, 0, aliased, proc);\n"
                "}\n",
                encoding="ascii",
            )
            _, summary_rf_tr = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, summary_rf_tr["special_transform_targets"])
            self.assertIn(2, summary_rf_tr["special_transform_targets"])

            # (e) Round-56 (4930248293): cross-unit scalar global copied into a local variable preserves provenance:
            src_ext.write_text('#include "global.h"\nconst int gSelectedId = 99;\n', encoding="ascii")
            src.write_text(
                '#include "global.h"\n'
                "extern const int gSelectedId;\n"
                "char *GetStringFromIndex(int index);\n"
                "char *CopyGlobalBad(void) { int id = gSelectedId; int id2 = id; return GetStringFromIndex(id2); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (f) Round-56 (4930248396): local structs named `row` in different functions do NOT collide:
            src_ext.write_text('#include "global.h"\nconst int gDummyExt = 0;\n', encoding="ascii")
            src.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "const u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void FnOther(void) { struct ShopRow row = { 2 }; (void)row; }\n"
                "void FnShopOk(void *proc) { struct ShopRow row = { 0 }; StartShopDialogue(row.msgId, proc); }\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

            # (g) Round-56 (4930248483): data-relocation address escape of mutable scalar global fails closed:
            src.write_text(
                '#include "global.h"\n'
                "int gEscId = 1;\n"
                "int *gEscPtr = &gEscId;\n"
                "char *GetStringFromIndex(int index);\n"
                "void MutViaPtr(void) { *gEscPtr = 99; }\n"
                "char *UseEscId(void) { return GetStringFromIndex(gEscId); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant write"):
                validate_compiled_references(ctx, target_count=3)

            # (h) Round-56 (4930248546): table-derived assignment to retained field enters shop validation:
            src.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "struct ShopRow gShopRow = { 0 };\n"
                "const u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "const int gBadBaseIds[1] = { 2 };\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void SetRowFromTable(int i) { gShopRow.msgId = gBadBaseIds[i]; }\n"
                "void RunShopBad(void *proc) { StartShopDialogue(gShopRow.msgId, proc); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (i) Round-57 (4931424390): extern scalar global assigned to global retained message field fails on dangling ID:
            src_ext.write_text('#include "global.h"\nconst int gSelectedId = 99;\n', encoding="ascii")
            src.write_text(
                '#include "global.h"\n'
                "extern const int gSelectedId;\n"
                "struct CustomMsgRow { int msgId; };\n"
                "struct CustomMsgRow gRow = { 0 };\n"
                "void SetRowFromGlobal(void) { gRow.msgId = gSelectedId; }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (j) Round-57 (4931424494): non-additive arithmetic (`* 2`, `<< 1`) on cross-unit scalar global fails closed:
            src_ext.write_text('#include "global.h"\nconst int gSelectedId = 2;\n', encoding="ascii")
            for bad_expr in ("gSelectedId * 2", "gSelectedId << 1"):
                src.write_text(
                    '#include "global.h"\n'
                    "extern const int gSelectedId;\n"
                    "char *GetStringFromIndex(int index);\n"
                    f"char *UseScaled(void) {{ return GetStringFromIndex({bad_expr}); }}\n",
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                    validate_compiled_references(ctx, target_count=3)
            # Also via local temporary:
            src.write_text(
                '#include "global.h"\n'
                "extern const int gSelectedId;\n"
                "char *GetStringFromIndex(int index);\n"
                "char *UseScaledLocal(void) { int id = gSelectedId * 2; return GetStringFromIndex(id); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unsupported expression"):
                validate_compiled_references(ctx, target_count=3)

            # (k) Round-57 (4931424575): pointer escape through struct field (passing gRef.ptr OR copying q = gRef.ptr) fails closed:
            src_ext.write_text('#include "global.h"\nvoid SetId(int *p) { *p = 99; }\n', encoding="ascii")
            for esc_body in (
                "void EscPass(void) { SetId(gRef.ptr); }\n",
                "void EscCopy(void) { int *q; q = gRef.ptr; *q = 99; }\n",
            ):
                src.write_text(
                    '#include "global.h"\n'
                    "struct ScalarRef { int *ptr; };\n"
                    "int gEscStructId = 1;\n"
                    "struct ScalarRef gRef = { &gEscStructId };\n"
                    "void SetId(int *p);\n"
                    "char *GetStringFromIndex(int index);\n"
                    + esc_body
                    + "char *UseEscStructId(void) { return GetStringFromIndex(gEscStructId); }\n",
                    encoding="ascii",
                )
                with self.assertRaisesRegex(CompiledInputError, "unresolved non-constant write"):
                    validate_compiled_references(ctx, target_count=3)

            # 50 (Round-58 — findings 4931796464, 4931796651, 4931796738, 4931796856):
            # (a) 4931796464: nested decoder write footprint BEFORE SetMsgTerminator must fit the
            #     live decode region (sMsgString.buffer1 = 0x555B in native English, 0x100B in localized)
            #     separately from normalized insertion/output lengths so `[Char]Z[X]` and `[Item]Z[X]`
            #     cannot overwrite parent scratch buffer2!
            cat_dir = work / "r58_decode_overlap"
            cat_dir.mkdir(exist_ok=True)
            (cat_dir / "textdefs.txt").write_text(
                "[X] = 0\n"
                "[NL] = 0x01\n"
                "[A] = 0x03\n"
                "[.] = 0x1F\n"
                "[Char] = 0x80, 0x12\n"
                "[Item] = 0x80, 0x22\n"
                "[SetColor0] = 0x80, 0x00\n"
                "[BadColorFF] = 0xFF\n"
                "[OkColor0C] = 0x0C\n"
                "[BadColor0D] = 0x0D\n",
                encoding="utf-8",
            )
            (cat_dir / "msg.h").write_text(
                "#ifndef MSG_H\n#define MSG_H\n"
                "#define MSG_000 0x0000\n"
                "#define MSG_001 0x0001\n"
                "#define MSG_002 0x0002\n"
                "#define MSG_COUNT 0x0003\n#endif\n",
                encoding="utf-8",
            )
            ev_dir = cat_dir / "events"
            ev_dir.mkdir(exist_ok=True)
            # Failing adversarial [Char]: A + 2000 [.] + [X] (2002B raw > 0x555, 2B normalized):
            (cat_dir / "texts.txt").write_text(
                "#0x0\nZero[X]\n"
                "## MSG_001\nA" + ("[.]" * 2000) + "[X]\n"
                "## MSG_002\n[Char]Z[X]\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GameCatalogError, "live decode region"):
                admit_english_catalog(
                    english_texts_path=cat_dir / "texts.txt",
                    english_definitions_path=cat_dir / "textdefs.txt",
                    target_header_path=cat_dir / "msg.h",
                    event_root_path=ev_dir,
                    character_name_targets=(1,),
                )
            # Exact off-by-one failing [Char]: A + 1364 [.] + [X] (1366 == 0x556 > 0x555):
            (cat_dir / "texts.txt").write_text(
                "#0x0\nZero[X]\n"
                "## MSG_001\nA" + ("[.]" * 1364) + "[X]\n"
                "## MSG_002\n[Char]Z[X]\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GameCatalogError, "live decode region"):
                admit_english_catalog(
                    english_texts_path=cat_dir / "texts.txt",
                    english_definitions_path=cat_dir / "textdefs.txt",
                    target_header_path=cat_dir / "msg.h",
                    event_root_path=ev_dir,
                    character_name_targets=(1,),
                )
            # Positive boundary [Char]: A + 1363 [.] + [X] (1365 == 0x555 <= 0x555) -> ADMITTED!
            (cat_dir / "texts.txt").write_text(
                "#0x0\nZero[X]\n"
                "## MSG_001\nA" + ("[.]" * 1363) + "[X]\n"
                "## MSG_002\n[Char]Z[X]\n",
                encoding="utf-8",
            )
            admit_english_catalog(
                english_texts_path=cat_dir / "texts.txt",
                english_definitions_path=cat_dir / "textdefs.txt",
                target_header_path=cat_dir / "msg.h",
                event_root_path=ev_dir,
                character_name_targets=(1,),
            )
            # Failing adversarial [Item]: A + 2000 [.] + [X] (2002B raw > 0x555, 2B normalized):
            (cat_dir / "texts.txt").write_text(
                "#0x0\nZero[X]\n"
                "## MSG_001\nA" + ("[.]" * 2000) + "[X]\n"
                "## MSG_002\n[Item]Z[X]\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GameCatalogError, "live decode region"):
                admit_english_catalog(
                    english_texts_path=cat_dir / "texts.txt",
                    english_definitions_path=cat_dir / "textdefs.txt",
                    target_header_path=cat_dir / "msg.h",
                    event_root_path=ev_dir,
                    item_name_targets=(1,),
                )
            # Positive [Item] preserving 4929057456: 255B wrapped across 180px lines + [.] + [X]
            # (257B decode <= 0x555, 256B norm <= 0x100, and fits talk_dialogue_240 renderer width):
            wrapped_255 = (("R" * 30) + "[NL]") * 8 + ("R" * 7)
            (cat_dir / "texts.txt").write_text(
                "#0x0\nZero[X]\n"
                "## MSG_001\n" + wrapped_255 + "[.][X]\n"
                "## MSG_002\n[Item]Z[X]\n",
                encoding="utf-8",
            )
            admit_english_catalog(
                english_texts_path=cat_dir / "texts.txt",
                english_definitions_path=cat_dir / "textdefs.txt",
                target_header_path=cat_dir / "msg.h",
                event_root_path=ev_dir,
                item_name_targets=(1,),
                item_article_kinds={1: "none"},
            )
            # Localized/CJK profile checks raw decode length against 0x100 insertion buffer:
            with self.assertRaisesRegex(ControlStreamError, "live decode region"):
                validate_final_payload_storage(
                    b"\x80\x12Z\x00",
                    source_name="cjk_char_decode_overlap",
                    max_storage_bytes=4000,
                    english_native_buffers=False,
                    native_english=False,
                    strict_opcodes=True,
                    char_decode_max_bytes=257,
                    char_raw_max_bytes=2,
                    char_substitution_max_bytes=1,
                )

            # (b) 4931796738: out-of-range color operands (e.g. 80 00 FF 41 00, 80 00 0D 41 00) rejected
            #     by admit_english_catalog, while valid 0x00..0x0C operands pass!
            for bad_tok in ("[BadColorFF]", "[BadColor0D]"):
                (cat_dir / "texts.txt").write_text(
                    "#0x0\nZero[X]\n"
                    f"## MSG_001\n[SetColor0]{bad_tok}A[X]\n"
                    "## MSG_002\nTwo[X]\n",
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(GameCatalogError, "out-of-range color operand"):
                    admit_english_catalog(
                        english_texts_path=cat_dir / "texts.txt",
                        english_definitions_path=cat_dir / "textdefs.txt",
                        target_header_path=cat_dir / "msg.h",
                        event_root_path=ev_dir,
                    )
            (cat_dir / "texts.txt").write_text(
                "#0x0\nZero[X]\n"
                "## MSG_001\n[SetColor0][OkColor0C]A[X]\n"
                "## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )
            admit_english_catalog(
                english_texts_path=cat_dir / "texts.txt",
                english_definitions_path=cat_dir / "textdefs.txt",
                target_header_path=cat_dir / "msg.h",
                event_root_path=ev_dir,
            )

            # (c) 4931796651: cross-unit scalar global (initializer + recorded writes) assigned to
            #     ItemData.nameTextId propagates into item_name_targets & item_article_kinds and
            #     rejects a 300-byte item name through admit_english_catalog!
            src_ext.write_text(
                '#include "global.h"\n'
                "int gSelectedId = 1;\n"
                "void UpdateSelectedId(void) { gSelectedId = 2; }\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "extern struct ItemData gItemData[];\n"
                "extern int gSelectedId;\n"
                "void AssignItemNameFromGlobal(void) { gItemData[0].nameTextId = gSelectedId; }\n",
                encoding="ascii",
            )
            _, summary_sg_item = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, summary_sg_item["item_name_targets"])
            self.assertIn(2, summary_sg_item["item_name_targets"])
            self.assertEqual(summary_sg_item["item_article_kinds"].get("0x0001"), ITEM_ARTICLE_JUNA_FRUIT)
            self.assertEqual(summary_sg_item["item_article_kinds"].get("0x0002"), ITEM_ARTICLE_JUNA_FRUIT)
            # End-to-end: 300-byte item name at target 1 (initializer) MUST be rejected by admit_english_catalog:
            (cat_dir / "texts.txt").write_text(
                "#0x0\nZero[X]\n"
                "## MSG_001\n" + ("I" * 300) + "[X]\n"
                "## MSG_002\nShort[X]\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GameCatalogError, "0x100|Tact"):
                admit_english_catalog(
                    english_texts_path=cat_dir / "texts.txt",
                    english_definitions_path=cat_dir / "textdefs.txt",
                    target_header_path=cat_dir / "msg.h",
                    compile_context_path=ctx,
                    event_root_path=ev_dir,
                )
            # End-to-end: 300-byte item name at target 2 (recorded write) MUST ALSO be rejected:
            (cat_dir / "texts.txt").write_text(
                "#0x0\nZero[X]\n"
                "## MSG_001\nShort[X]\n"
                "## MSG_002\n" + ("I" * 300) + "[X]\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GameCatalogError, "0x100|Tact"):
                admit_english_catalog(
                    english_texts_path=cat_dir / "texts.txt",
                    english_definitions_path=cat_dir / "textdefs.txt",
                    target_header_path=cat_dir / "msg.h",
                    compile_context_path=ctx,
                    event_root_path=ev_dir,
                )
            # Positive control: short item names at both 1 and 2 pass end-to-end!
            (cat_dir / "texts.txt").write_text(
                "#0x0\nZero[X]\n"
                "## MSG_001\nShort1[X]\n"
                "## MSG_002\nShort2[X]\n",
                encoding="utf-8",
            )
            admit_english_catalog(
                english_texts_path=cat_dir / "texts.txt",
                english_definitions_path=cat_dir / "textdefs.txt",
                target_header_path=cat_dir / "msg.h",
                compile_context_path=ctx,
                event_root_path=ev_dir,
            )

            # (d) 4931796856: file-scope `static` struct owners are isolated by unit and ELF binding
            #     in BOTH shop-offset validation AND helpbox/special-transform provenance, while
            #     external/global struct owners continue to resolve across units!
            # (d1) Shop validation: private `static sRow = {2}` in unit B must NOT break unit A's `static sRow = {0}`:
            src_ext.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "static const struct ShopRow sRow = { 2 };\n"
                "int KeepOtherStaticRow(void) { return sRow.msgId; }\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "const u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "static const struct ShopRow sRow = { 0 };\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void ShopOwnStaticOk(void *proc) { StartShopDialogue(sRow.msgId, proc); }\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)
            # Negative control: same-unit `static sRow = {2}` MUST still fail shop offset validation!
            src.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "const u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "static const struct ShopRow sRow = { 2 };\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void ShopOwnStaticBad(void *proc) { StartShopDialogue(sRow.msgId, proc); }\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (d2) Helpbox/transform provenance (compiled_inputs.py:9005-9006): private `static sRow = {1}`
            #      in unit B must NOT inherit helpbox transform limits from unit A's `static sRow = {0}`!
            src_ext.write_text(
                '#include "global.h"\n'
                "struct CustomMsgRow { int msgId; };\n"
                "static const struct CustomMsgRow sRow = { 1 };\n"
                "char *GetStringFromIndex(int index);\n"
                "char *ReadOtherStaticRow(void) { return GetStringFromIndex(sRow.msgId); }\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "struct CustomMsgRow { int msgId; };\n"
                "static const struct CustomMsgRow sRow = { 0 };\n"
                "void StartHelpBox(int x, int y, int mid, void *proc);\n"
                "void OpenOwnStaticHelp(void *proc) { StartHelpBox(0, 0, sRow.msgId, proc); }\n",
                encoding="ascii",
            )
            _, summary_static_hb = validate_compiled_references(ctx, target_count=3)
            self.assertIn(0, summary_static_hb["special_transform_targets"])
            self.assertNotIn(1, summary_static_hb["special_transform_targets"])

            # (d3) External/global owner STILL resolves across units (both shop failure & helpbox transform),
            #      AND ignores an unrelated 3rd unit's private `static` struct with the exact same name!
            src_priv = work / "priv_static_owner.c"
            obj_priv = work / "priv_static_owner.o"
            ctx3 = _write_context(
                work / "ctx3_r58.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/r58_main.c",
                        source_path=src,
                        object_path=work / "r58_main.o",
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/r58_ext.c",
                        source_path=src_ext,
                        object_path=work / "r58_ext.o",
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/r58_priv.c",
                        source_path=src_priv,
                        object_path=obj_priv,
                    ),
                ],
            )
            # External gRow = {0} in unit B, valid shop call in unit A, unrelated private static gRow = {2} in unit C -> PASSES!
            src_ext.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "const struct ShopRow gSharedRow = { 0 };\n",
                encoding="ascii",
            )
            src_priv.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "static const struct ShopRow gSharedRow = { 2 };\n"
                "int KeepPrivSameName(void) { return gSharedRow.msgId; }\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "const u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "extern const struct ShopRow gSharedRow;\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void StartHelpBox(int x, int y, int mid, void *proc);\n"
                "void UseExternalRowOk(void *proc) {\n"
                "    StartShopDialogue(gSharedRow.msgId, proc);\n"
                "    StartHelpBox(0, 0, gSharedRow.msgId, proc);\n"
                "}\n",
                encoding="ascii",
            )
            _, summary_ext_iso = validate_compiled_references(ctx3, target_count=3)
            self.assertIn(0, summary_ext_iso["special_transform_targets"])
            self.assertNotIn(2, summary_ext_iso["special_transform_targets"])
            # Negative control: external gSharedRow = {2} in unit B MUST fail unit A's shop call AND propagate to helpbox!
            src_ext.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "const struct ShopRow gSharedRow = { 2 };\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                validate_compiled_references(ctx3, target_count=3)
            src.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "extern const struct ShopRow gSharedRow;\n"
                "void StartHelpBox(int x, int y, int mid, void *proc);\n"
                "void HelpExternalRow(void *proc) { StartHelpBox(0, 0, gSharedRow.msgId, proc); }\n",
                encoding="ascii",
            )
            _, summary_ext_hb = validate_compiled_references(ctx3, target_count=3)
            self.assertIn(2, summary_ext_hb["special_transform_targets"])

            # (d4) Table-derived writes (`field_table_refs`) to file-scope static owners are also unit-isolated:
            src_ext.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "static struct ShopRow sDynRow = { 0 };\n"
                "static const int sBadTbl[1] = { 2 };\n"
                "void WriteOtherStatic(int i) { sDynRow.msgId = sBadTbl[i]; }\n",
                encoding="ascii",
            )
            src.write_text(
                '#include "global.h"\n'
                "struct ShopRow { int msgId; };\n"
                "const u16 gShopDialogueOffsetLut[3] = { 0, 1, 2 };\n"
                "static struct ShopRow sDynRow = { 0 };\n"
                "static const int sOkTbl[1] = { 0 };\n"
                "void StartShopDialogue(int baseTextId, void *proc);\n"
                "void WriteAndShopOwnStatic(int i, void *proc) {\n"
                "    sDynRow.msgId = sOkTbl[i];\n"
                "    StartShopDialogue(sDynRow.msgId, proc);\n"
                "}\n",
                encoding="ascii",
            )
            validate_compiled_references(ctx, target_count=3)

    def test_round59_member_callbacks_and_elf_strong_weak_joins(self):
        from scripts.localization.game_catalog.compiled_inputs import _parse_tree_original

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            cat_dir = work / "cat"
            cat_dir.mkdir()
            ev_dir = work / "events"
            ev_dir.mkdir()
            files = _write_minimal_english_set(cat_dir, count=3)

            # === (1) 4932541732: Member-qualified callbacks excluded in ALL THREE call scans ===
            cb_src = work / "member_cb.c"
            cb_ctx = _write_context(
                work / "ctx_cb.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/member_cb.c",
                        source_path=cb_src,
                        object_path=work / "member_cb.o",
                    ),
                ],
            )
            # (1a) Exact repro: `GetStringFromIndex(1); ops.GetStringFromIndex(2); GetStringTextBox(NULL, w, h);`
            #      and arrow-qualified `p->GetStringFromIndex(2)` MUST NOT overwrite tracked cache -> message 1
            #      keeps its transform-capacity requirement AND fails admission when [Tact] overflows!
            cb_src.write_text(
                '#include "global.h"\n'
                "struct Ops {\n"
                "    char *(*GetStringFromIndex)(int);\n"
                "    void (*GetStringTextBox)(const char *, int *, int *);\n"
                "    void (*StartHelpBox)(int, int, int, void *);\n"
                "    void (*StartShopDialogue)(int, void *);\n"
                "};\n"
                "char *GetStringFromIndex(int index);\n"
                "void GetStringTextBox(const char *str, int *w, int *h);\n"
                "void CheckMemberOverwrite(struct Ops ops, struct Ops *p, int *w, int *h) {\n"
                "    GetStringFromIndex(1);\n"
                "    ops.GetStringFromIndex(2);\n"
                "    p->GetStringFromIndex(999);\n"
                "    GetStringTextBox(0, w, h);\n"
                "}\n",
                encoding="ascii",
            )
            _, cb_summary = validate_compiled_references(cb_ctx, target_count=3)
            self.assertIn(1, cb_summary["special_transform_targets"])
            self.assertNotIn(2, cb_summary["special_transform_targets"])
            self.assertEqual(cb_summary["direct_call_count"], 1)

            # End-to-end admission rejects overflowing [Tact] in message 1 despite ops.GetStringFromIndex(2):
            files["texts"].write_text(
                "#0x0\nZero[X]\n"
                "## MSG_ONE\n[Tact]" + ("A" * 850) + "[X]\n"
                "## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GameCatalogError, "transform|overflow|capacity|0x356|854"):
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    compile_context_path=cb_ctx,
                    event_root_path=ev_dir,
                )
            # Positive control: short message 1 admits cleanly:
            files["texts"].write_text(
                "#0x0\nZero[X]\n"
                "## MSG_ONE\n[Tact]Ok[X]\n"
                "## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )
            admit_english_catalog(
                english_texts_path=files["texts"],
                english_definitions_path=files["defs"],
                target_header_path=files["header"],
                compile_context_path=cb_ctx,
                event_root_path=ev_dir,
            )

            # (1b) Direct-call & transform-consumer matchers MUST NOT falsely reject valid member callbacks
            #      with out-of-range arguments or falsely mark message 1 as transform-consumed via ops.GetStringTextBox!
            cb_src.write_text(
                '#include "global.h"\n'
                "struct Ops {\n"
                "    char *(*GetStringFromIndex)(int);\n"
                "    void (*GetStringTextBox)(const char *, int *, int *);\n"
                "    void (*StartHelpBox)(int, int, int, void *);\n"
                "    void (*StartShopDialogue)(int, void *);\n"
                "};\n"
                "char *GetStringFromIndex(int index);\n"
                "void ValidCallbacksOnly(struct Ops ops, struct Ops *p, int *w, int *h, void *proc) {\n"
                "    GetStringFromIndex(1);\n"
                "    ops.GetStringFromIndex(999);\n"
                "    p->GetStringFromIndex(999);\n"
                "    ops.StartHelpBox(0, 0, 999, proc);\n"
                "    p->StartHelpBox(0, 0, 999, proc);\n"
                "    ops.StartShopDialogue(999, proc);\n"
                "    p->StartShopDialogue(999, proc);\n"
                "    ops.GetStringTextBox(0, w, h);\n"
                "    p->GetStringTextBox(0, w, h);\n"
                "}\n",
                encoding="ascii",
            )
            _, cb_only_summary = validate_compiled_references(cb_ctx, target_count=3)
            self.assertEqual(cb_only_summary["direct_call_count"], 1)
            self.assertEqual(cb_only_summary["shop_call_count"], 0)
            self.assertNotIn(1, cb_only_summary["special_transform_targets"])

            # (1c) Negative control: real unqualified GetStringFromIndex(2) DOES overwrite cache before GetStringTextBox:
            cb_src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "void GetStringTextBox(const char *str, int *w, int *h);\n"
                "void RealOverwrite(int *w, int *h) {\n"
                "    GetStringFromIndex(1);\n"
                "    GetStringFromIndex(2);\n"
                "    GetStringTextBox(0, w, h);\n"
                "}\n",
                encoding="ascii",
            )
            _, real_ov_summary = validate_compiled_references(cb_ctx, target_count=3)
            self.assertIn(2, real_ov_summary["special_transform_targets"])
            self.assertNotIn(1, real_ov_summary["special_transform_targets"])

            # (1d) Whitespace around `.` / `->` is also excluded while `a > GetStringFromIndex (1)` stays included:
            ws_direct, ws_shop, *_ = _parse_tree_original(
                ";; Function WsMemberCheck (null)\n"
                ";; enabled by -tree-original\n"
                "{\n"
                "  GetStringFromIndex (1);\n"
                "  ops . GetStringFromIndex (999);\n"
                "  p -> GetStringFromIndex (999);\n"
                "  ops . StartHelpBox (0, 0, 999, 0B);\n"
                "  p -> StartShopDialogue (999, 0B);\n"
                "  ops . GetStringTextBox (0B, w, h);\n"
                "  p -> GetStringTextBox (0B, w, h);\n"
                "  GetStringTextBox (0B, w, h);\n"
                "  if (a > GetStringFromIndex (2))\n"
                "    {\n"
                "    }\n"
                "}\n"
            )
            self.assertEqual([(c["function"], c["value"]) for c in ws_direct], [
                ("GetStringFromIndex", 1),
                ("GetStringFromIndex", 2),
            ])
            self.assertEqual(ws_shop, [])
            self.assertTrue(ws_direct[0]["special_transform"])

            # === (2) 4932541839: Order-independent ELF strong > weak resolution & ambiguity rejection ===
            u_a = work / "elf_a.c"
            u_b = work / "elf_b.c"
            u_c = work / "elf_c.c"
            unit_a = _unit_dict(
                self.compiler, logical_source="src/elf_a.c", source_path=u_a, object_path=work / "elf_a.o"
            )
            unit_b = _unit_dict(
                self.compiler, logical_source="src/elf_b.c", source_path=u_b, object_path=work / "elf_b.o"
            )
            unit_c = _unit_dict(
                self.compiler, logical_source="src/elf_c.c", source_path=u_c, object_path=work / "elf_c.o"
            )
            ctx_abc = _write_context(work / "ctx_abc.json", [unit_a, unit_b, unit_c])
            ctx_bac = _write_context(work / "ctx_bac.json", [unit_b, unit_a, unit_c])

            # (2a) Array join: strong {99} + weak {1} + separate caller -> BOTH orders MUST fail!
            u_a.write_text('#include "global.h"\nconst u16 gIds[1] = { 99 };\n', encoding="ascii")
            u_b.write_text(
                '#include "global.h"\n__attribute__((weak)) const u16 gIds[1] = { 1 };\n',
                encoding="ascii",
            )
            u_c.write_text(
                '#include "global.h"\n'
                "extern const u16 gIds[1];\n"
                "char *GetStringFromIndex(int index);\n"
                "void CallArr(int i) { GetStringFromIndex(gIds[i]); }\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="array-strong99-weak1", order=label):
                    with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                        validate_compiled_references(ctx_p, target_count=3)

            # Same-TU caller inside the weak unit itself MUST also see the strong {99} override!
            u_b.write_text(
                '#include "global.h"\n'
                "__attribute__((weak)) const u16 gIds[1] = { 1 };\n"
                "char *GetStringFromIndex(int index);\n"
                "void CallWeakOwnArr(int i) { GetStringFromIndex(gIds[i]); }\n",
                encoding="ascii",
            )
            u_c.write_text('#include "global.h"\nvoid DummyC(void) {}\n', encoding="ascii")
            for label, ctx_p in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="array-caller-in-weak-tu", order=label):
                    with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                        validate_compiled_references(ctx_p, target_count=3)

            # Flip values: strong {1} beats weak {99} -> BOTH orders MUST pass!
            u_a.write_text('#include "global.h"\nconst u16 gIds[1] = { 1 };\n', encoding="ascii")
            u_b.write_text(
                '#include "global.h"\n__attribute__((weak)) const u16 gIds[1] = { 99 };\n',
                encoding="ascii",
            )
            u_c.write_text(
                '#include "global.h"\n'
                "extern const u16 gIds[1];\n"
                "char *GetStringFromIndex(int index);\n"
                "void CallArrOk(int i) { GetStringFromIndex(gIds[i]); }\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="array-strong1-weak99", order=label):
                    validate_compiled_references(ctx_p, target_count=3)

            # Ambiguous array ownership: two weak defs (no strong) OR two strong defs -> BOTH orders fail!
            for kind, decl_a, decl_b in (
                (
                    "two-weak",
                    "__attribute__((weak)) const u16 gIds[1] = { 1 };",
                    "__attribute__((weak)) const u16 gIds[1] = { 2 };",
                ),
                (
                    "two-strong",
                    "const u16 gIds[1] = { 1 };",
                    "const u16 gIds[1] = { 99 };",
                ),
            ):
                u_a.write_text(f'#include "global.h"\n{decl_a}\n', encoding="ascii")
                u_b.write_text(f'#include "global.h"\n{decl_b}\n', encoding="ascii")
                for label, ctx_p in (("ab", ctx_abc), ("ba", ctx_bac)):
                    with self.subTest(case=f"array-ambiguous-{kind}", order=label):
                        with self.assertRaisesRegex(CompiledInputError, "ambiguous"):
                            validate_compiled_references(ctx_p, target_count=3)

            # (2b) Scalar join: strong 99 + weak 1 -> BOTH orders fail; strong 1 + weak 99 -> BOTH pass;
            #      two weak or two strong -> BOTH fail with ambiguous!
            u_a.write_text('#include "global.h"\nconst int gMid = 99;\n', encoding="ascii")
            u_b.write_text('#include "global.h"\n__attribute__((weak)) const int gMid = 1;\n', encoding="ascii")
            u_c.write_text(
                '#include "global.h"\n'
                "extern const int gMid;\n"
                "char *GetStringFromIndex(int index);\n"
                "void CallScalar(void) { GetStringFromIndex(gMid); }\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="scalar-strong99-weak1", order=label):
                    with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                        validate_compiled_references(ctx_p, target_count=3)

            u_a.write_text('#include "global.h"\nconst int gMid = 1;\n', encoding="ascii")
            u_b.write_text('#include "global.h"\n__attribute__((weak)) const int gMid = 99;\n', encoding="ascii")
            for label, ctx_p in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="scalar-strong1-weak99", order=label):
                    validate_compiled_references(ctx_p, target_count=3)

            u_a.write_text('#include "global.h"\n__attribute__((weak)) const int gMid = 1;\n', encoding="ascii")
            u_b.write_text('#include "global.h"\n__attribute__((weak)) const int gMid = 2;\n', encoding="ascii")
            for label, ctx_p in (("ab", ctx_abc), ("ba", ctx_bac)):
                with self.subTest(case="scalar-ambiguous-two-weak", order=label):
                    with self.assertRaisesRegex(CompiledInputError, "ambiguous"):
                        validate_compiled_references(ctx_p, target_count=3)

            # (2c) Function join (`StartShopDialogue`): strong wrapper with offset {99} beats weak wrapper
            #      with offset {0} in BOTH orders (for both separate caller and weak-TU caller);
            #      flipping offsets passes in BOTH orders; duplicate weak/strong fails as ambiguous!
            u_a.write_text(
                '#include "global.h"\n'
                "static const u8 gShopDialogueOffsetLut[1] = { 99 };\n"
                "void StartShopDialogue(int base, void *proc) { (void)base; (void)proc; (void)gShopDialogueOffsetLut[0]; }\n",
                encoding="ascii",
            )
            u_b.write_text(
                '#include "global.h"\n'
                "static const u8 gShopDialogueOffsetLut[1] = { 0 };\n"
                "__attribute__((weak)) void StartShopDialogue(int base, void *proc) { (void)base; (void)proc; (void)gShopDialogueOffsetLut[0]; }\n"
                "void CallFromWeakShopTu(void *proc) { StartShopDialogue(0, proc); }\n",
                encoding="ascii",
            )
            u_c.write_text(
                '#include "global.h"\n'
                "void StartShopDialogue(int base, void *proc);\n"
                "void CallShopExt(void *proc) { StartShopDialogue(0, proc); }\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="func-strong99-weak0", order=label):
                    with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                        validate_compiled_references(ctx_p, target_count=3)

            u_a.write_text(
                '#include "global.h"\n'
                "static const u8 gShopDialogueOffsetLut[1] = { 0 };\n"
                "void StartShopDialogue(int base, void *proc) { (void)base; (void)proc; (void)gShopDialogueOffsetLut[0]; }\n",
                encoding="ascii",
            )
            u_b.write_text(
                '#include "global.h"\n'
                "static const u8 gShopDialogueOffsetLut[1] = { 99 };\n"
                "__attribute__((weak)) void StartShopDialogue(int base, void *proc) { (void)base; (void)proc; (void)gShopDialogueOffsetLut[0]; }\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="func-strong0-weak99", order=label):
                    validate_compiled_references(ctx_p, target_count=3)

            u_a.write_text(
                '#include "global.h"\n'
                "static const u8 gShopDialogueOffsetLut[1] = { 0 };\n"
                "__attribute__((weak)) void StartShopDialogue(int base, void *proc) { (void)base; (void)proc; (void)gShopDialogueOffsetLut[0]; }\n",
                encoding="ascii",
            )
            u_b.write_text(
                '#include "global.h"\n'
                "static const u8 gShopDialogueOffsetLut[1] = { 1 };\n"
                "__attribute__((weak)) void StartShopDialogue(int base, void *proc) { (void)base; (void)proc; (void)gShopDialogueOffsetLut[0]; }\n",
                encoding="ascii",
            )
            for label, ctx_p in (("ab", ctx_abc), ("ba", ctx_bac)):
                with self.subTest(case="func-ambiguous-two-weak", order=label):
                    with self.assertRaisesRegex(CompiledInputError, "ambiguous"):
                        validate_compiled_references(ctx_p, target_count=3)

            # (2d) Event join (`EventScr`): strong TEXTSHOW(99) beats weak TEXTSHOW(1) in BOTH orders;
            #      strong TEXTSHOW(1) beats weak TEXTSHOW(99) in BOTH orders; weak-TU caller calling overridden
            #      weak helper replays against strong winner; ambiguous two-weak or two-strong fails closed!
            ev_hdr = '#include "global.h"\n#include "event.h"\n#include "eventscript.h"\n#include "EAstdlib.h"\n'
            u_a.write_text(
                ev_hdr + "const EventScr gEvHelper[] = { TEXTSHOW(99) REMA ENDA };\n",
                encoding="ascii",
            )
            u_b.write_text(
                ev_hdr + "__attribute__((weak)) const EventScr gEvHelper[] = { TEXTSHOW(1) REMA ENDA };\n",
                encoding="ascii",
            )
            u_c.write_text(
                ev_hdr
                + "extern const EventScr gEvHelper[];\n"
                + "const EventScr gEvCaller[] = { CALL(gEvHelper) ENDA };\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="event-strong99-weak1", order=label):
                    with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                        validate_compiled_references(ctx_p, target_count=3)

            # Flip: strong TEXTSHOW(1) overrides weak TEXTSHOW(99) -> BOTH orders pass!
            u_a.write_text(
                ev_hdr + "const EventScr gEvHelper[] = { TEXTSHOW(1) REMA ENDA };\n",
                encoding="ascii",
            )
            u_b.write_text(
                ev_hdr + "__attribute__((weak)) const EventScr gEvHelper[] = { TEXTSHOW(99) REMA ENDA };\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="event-strong1-weak99", order=label):
                    validate_compiled_references(ctx_p, target_count=3)

            # Same-TU caller in weak unit passing SVAL(2, 99) to weak no-op overridden by strong TEXTSHOW(-1):
            u_a.write_text(
                ev_hdr + "const EventScr gEvHelper[] = { TEXTSHOW(0xFFFF) REMA ENDA };\n",
                encoding="ascii",
            )
            u_b.write_text(
                ev_hdr
                + "__attribute__((weak)) const EventScr gEvHelper[] = { ENDA };\n"
                + "const EventScr gEvWeakTuCaller[] = { SVAL(2, 99) CALL(gEvHelper) ENDA };\n",
                encoding="ascii",
            )
            u_c.write_text('#include "global.h"\nvoid DummyEvC(void) {}\n', encoding="ascii")
            for label, ctx_p in (("strong-then-weak", ctx_abc), ("weak-then-strong", ctx_bac)):
                with self.subTest(case="event-caller-in-weak-tu", order=label):
                    with self.assertRaisesRegex(CompiledInputError, "outside the active message set"):
                        validate_compiled_references(ctx_p, target_count=3)

            # Ambiguous EventScr ownership: two weak defs (no strong) OR two strong defs -> BOTH orders fail!
            for kind, decl_a, decl_b in (
                (
                    "two-weak",
                    "__attribute__((weak)) const EventScr gEvHelper[] = { TEXTSHOW(1) REMA ENDA };",
                    "__attribute__((weak)) const EventScr gEvHelper[] = { TEXTSHOW(2) REMA ENDA };",
                ),
                (
                    "two-strong",
                    "const EventScr gEvHelper[] = { TEXTSHOW(1) REMA ENDA };",
                    "const EventScr gEvHelper[] = { TEXTSHOW(2) REMA ENDA };",
                ),
            ):
                u_a.write_text(ev_hdr + decl_a + "\n", encoding="ascii")
                u_b.write_text(ev_hdr + decl_b + "\n", encoding="ascii")
                for label, ctx_p in (("ab", ctx_abc), ("ba", ctx_bac)):
                    with self.subTest(case=f"event-ambiguous-{kind}", order=label):
                        with self.assertRaisesRegex(CompiledInputError, "ambiguous"):
                            validate_compiled_references(ctx_p, target_count=3)

    def test_pr530_review_6356160610_direct_cache_transforms_shadowing_displayface_and_process_pool(self):
        """PR #530 review 6356160610: direct cache-transform seams (4933442113), lexical callee shadowing (4933442236), Event1E_ DISPLAYFACE byte-sized portrait resolution (4933442314), and ProcessPoolExecutor collection."""
        from unittest.mock import patch
        from scripts.localization.game_catalog import compiled_inputs as _ci
        from scripts.localization.game_catalog.compiled_inputs import (
            _extract_local_fnptr_decl_name,
            _parse_tree_original,
            collect_compiled_observations,
        )
        from scripts.localization.game_catalog.control_streams import (
            ControlStreamError,
            validate_final_payload_storage,
        )

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r6356160610-", dir=ROOT / "build") as td:
            work = Path(td)
            cat_dir = work / "cat"
            cat_dir.mkdir()
            files = _write_minimal_english_set(cat_dir, count=3)
            ev_dir = work / "events"
            ev_dir.mkdir()
            src = work / "unit.c"
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/unit.c",
                        source_path=src,
                        object_path=work / "unit.o",
                    ),
                ],
            )

            # === (1) Finding 4933442113: direct StringInsertSpecialPrefixIfNeeded / ByCtrl / StrInsertTact ===
            # (1a) GetStringFromIndex(1); StringInsertSpecialPrefixIfNeeded();
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "char *UseIfNeeded(void) {\n"
                "    GetStringFromIndex(1);\n"
                "    return StringInsertSpecialPrefixIfNeeded();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_if = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, sum_if["special_transform_targets"])
            self.assertNotIn(1, sum_if["unconditional_special_transform_targets"])

            def _wrap_ascii(n: int, chunk: int = 16) -> str:
                parts: list[str] = []
                rem = n
                while rem > chunk:
                    parts.append(("A" * (chunk - 1)) + "[LF]")
                    rem -= chunk
                if rem > 0:
                    parts.append("A" * rem)
                return "".join(parts)

            # [Tact] + 850 ASCII bytes expands to 861B > 854B (0x356) -> MUST fail admission!
            files["texts"].write_text(
                "#0x0\nZero[X]\n"
                "## MSG_ONE\n[Tact]" + _wrap_ascii(850) + "[X]\n"
                "## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    compile_context_path=ctx,
                    event_root_path=ev_dir,
                )
            # Exact fit: [Tact] (max 10B) + 843 ASCII + NUL == 854B == 0x356 -> passes!
            files["texts"].write_text(
                "#0x0\nZero[X]\n"
                "## MSG_ONE\n[Tact]" + _wrap_ascii(843) + "[X]\n"
                "## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )
            admit_english_catalog(
                english_texts_path=files["texts"],
                english_definitions_path=files["defs"],
                target_header_path=files["header"],
                compile_context_path=ctx,
                event_root_path=ev_dir,
            )
            # Substitution-free 854 ASCII bytes + NUL bypasses buffer3 in StringInsertSpecialPrefixIfNeeded -> passes!
            files["texts"].write_text(
                "#0x0\nZero[X]\n"
                "## MSG_ONE\n" + _wrap_ascii(854) + "[X]\n"
                "## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )
            admit_english_catalog(
                english_texts_path=files["texts"],
                english_definitions_path=files["defs"],
                target_header_path=files["header"],
                compile_context_path=ctx,
                event_root_path=ev_dir,
            )

            # (1b) GetStringFromIndex(1); StringInsertSpecialPrefixByCtrl(); (NO substitution-free bypass!)
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixByCtrl(void);\n"
                "char *UseByCtrl(void) {\n"
                "    GetStringFromIndex(1);\n"
                "    return StringInsertSpecialPrefixByCtrl();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_by = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, sum_by["special_transform_targets"])
            self.assertIn(1, sum_by["unconditional_special_transform_targets"])
            # 854 ASCII bytes + NUL (no substitutions) overflows buffer3 in direct ByCtrl -> MUST fail!
            with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    compile_context_path=ctx,
                    event_root_path=ev_dir,
                )
            # [Tact] + 850 ASCII bytes also fails direct ByCtrl!
            files["texts"].write_text(
                "#0x0\nZero[X]\n"
                "## MSG_ONE\n[Tact]" + _wrap_ascii(850) + "[X]\n"
                "## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    compile_context_path=ctx,
                    event_root_path=ev_dir,
                )
            # Exact fit: 853 ASCII bytes + NUL == 854B == 0x356 passes direct ByCtrl!
            files["texts"].write_text(
                "#0x0\nZero[X]\n"
                "## MSG_ONE\n" + _wrap_ascii(853) + "[X]\n"
                "## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )
            admit_english_catalog(
                english_texts_path=files["texts"],
                english_definitions_path=files["defs"],
                target_header_path=files["header"],
                compile_context_path=ctx,
                event_root_path=ev_dir,
            )

            # (1c) Direct StrInsertTact() enforces 0x100 Tact buffer without adding an item article prefix:
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StrInsertTact(void);\n"
                "char *UseTact(void) {\n"
                "    GetStringFromIndex(1);\n"
                "    return StrInsertTact();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_tact = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, sum_tact["tact_transform_targets"])
            self.assertNotIn(1, sum_tact["item_name_targets"])
            files["texts"].write_text(
                "#0x0\nZero[X]\n"
                "## MSG_ONE\n" + _wrap_ascii(256) + "[X]\n"
                "## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(GameCatalogError, "0x100|Tact"):
                admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    compile_context_path=ctx,
                    event_root_path=ev_dir,
                )
            files["texts"].write_text(
                "#0x0\nZero[X]\n"
                "## MSG_ONE\n" + _wrap_ascii(255) + "[X]\n"
                "## MSG_002\nTwo[X]\n",
                encoding="utf-8",
            )
            admit_english_catalog(
                english_texts_path=files["texts"],
                english_definitions_path=files["defs"],
                target_header_path=files["header"],
                compile_context_path=ctx,
                event_root_path=ev_dir,
            )

            # (1d) Overwritten-cache control: dominating GetStringFromIndex(2) kills 1 before IfNeeded:
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "char *Overwritten(void) {\n"
                "    GetStringFromIndex(1);\n"
                "    GetStringFromIndex(2);\n"
                "    return StringInsertSpecialPrefixIfNeeded();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_ov = validate_compiled_references(ctx, target_count=3)
            self.assertNotIn(1, sum_ov["special_transform_targets"])
            self.assertIn(2, sum_ov["special_transform_targets"])

            # (1e) Localized 0x400 transform output: substitution-free 1024B passes IfNeeded, fails ByCtrl:
            validate_final_payload_storage(
                (b"L" * 1024) + b"\x00",
                source_name="localized ifneeded bypass",
                max_storage_bytes=0x1600,
                english_native_buffers=False,
                force_special_transform=True,
                unconditional_special_transform=False,
            )
            with self.assertRaisesRegex(ControlStreamError, "0x400"):
                validate_final_payload_storage(
                    (b"L" * 1024) + b"\x00",
                    source_name="localized direct byctrl",
                    max_storage_bytes=0x1600,
                    english_native_buffers=False,
                    force_special_transform=True,
                    unconditional_special_transform=True,
                )

            # === (2) Finding 4933442236: lexical binding for shadowed function-pointer params & locals ===
            # (2a) Exact repro: function-pointer parameter shadows GetStringFromIndex -> NOT rejected!
            src.write_text(
                '#include "global.h"\n'
                "void Invoke(char *(*GetStringFromIndex)(int)) {\n"
                "    GetStringFromIndex(999);\n"
                "    (*GetStringFromIndex)(998);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_fp_param = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(sum_fp_param["direct_call_count"], 0)

            # (2b) Typedef function-pointer parameters shadowing engine lookups AND transform consumers:
            src.write_text(
                '#include "global.h"\n'
                "typedef char *(*MsgFn)(int);\n"
                "typedef char *(*TransformFn)(void);\n"
                "typedef void (*BoxFn)(const char *, int *, int *);\n"
                "char *GetStringFromIndex(int index);\n"
                "void InvokeTypedef(MsgFn GetStringFromIndex) {\n"
                "    GetStringFromIndex(999);\n"
                "}\n"
                "void ShadowConsumers(\n"
                "    TransformFn StringInsertSpecialPrefixIfNeeded,\n"
                "    TransformFn StringInsertSpecialPrefixByCtrl,\n"
                "    TransformFn StrInsertTact,\n"
                "    BoxFn GetStringTextBox,\n"
                "    int *w, int *h\n"
                ") {\n"
                "    GetStringFromIndex(1);\n"
                "    StringInsertSpecialPrefixIfNeeded();\n"
                "    StringInsertSpecialPrefixByCtrl();\n"
                "    StrInsertTact();\n"
                "    GetStringTextBox(0, w, h);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_tp = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(sum_tp["direct_call_count"], 1)
            self.assertEqual(sum_tp["special_transform_targets"], [])
            self.assertEqual(sum_tp["unconditional_special_transform_targets"], [])
            self.assertEqual(sum_tp["tact_transform_targets"], [])

            # (2c) Inner-block local function-pointer shadowing preserves outer cache write AND
            #      non-shadowed calls after the inner block ends are still recognized!
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "void ScopedShadow(char *(*cb)(int), char *(*tcb)(void)) {\n"
                "    GetStringFromIndex(1);\n"
                "    {\n"
                "        char *(*GetStringFromIndex)(int) = cb;\n"
                "        char *(*StringInsertSpecialPrefixIfNeeded)(void) = tcb;\n"
                "        GetStringFromIndex(999);\n"
                "        StringInsertSpecialPrefixIfNeeded();\n"
                "    }\n"
                "    StringInsertSpecialPrefixIfNeeded();\n"
                "    GetStringFromIndex(2);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_scoped = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(sum_scoped["direct_call_count"], 2)
            self.assertIn(1, sum_scoped["special_transform_targets"])
            self.assertNotIn(2, sum_scoped["special_transform_targets"])

            # Negative control: invalid call AFTER the inner shadowing block ends MUST still fail!
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "void BadAfterBlock(char *(*cb)(int)) {\n"
                "    {\n"
                "        char *(*GetStringFromIndex)(int) = cb;\n"
                "        GetStringFromIndex(999);\n"
                "    }\n"
                "    GetStringFromIndex(998);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "998.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            # (2d) Mixed declaration in same block (gnu89): call BEFORE decl is validated, AFTER is shadowed!
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "void MixedDecl(char *(*cb)(int)) {\n"
                "    GetStringFromIndex(1);\n"
                "    char *(*GetStringFromIndex)(int) = cb;\n"
                "    GetStringFromIndex(999);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_mixed = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(sum_mixed["direct_call_count"], 1)

            # (2e) Inner `extern` function redeclaration un-shadows outer param and does not false-match as call!
            src.write_text(
                '#include "global.h"\n'
                "void UnshadowExtern(char *(*GetStringFromIndex)(int)) {\n"
                "    GetStringFromIndex(999);\n"
                "    {\n"
                "        extern char *GetStringFromIndex(int);\n"
                "        GetStringFromIndex(1);\n"
                "    }\n"
                "    GetStringFromIndex(998);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_ext = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(sum_ext["direct_call_count"], 1)

            # (2f) Raw C declarator forms and non-declaration negatives in _extract_local_fnptr_decl_name:
            self.assertEqual(
                _extract_local_fnptr_decl_name("    char *(*GetStringFromIndex)(int) = cb;"),
                "GetStringFromIndex",
            )
            self.assertEqual(
                _extract_local_fnptr_decl_name("    char *(*const GetStringFromIndex[2])(int) = {0};"),
                "GetStringFromIndex",
            )
            self.assertEqual(
                _extract_local_fnptr_decl_name("    char *(*(*GetStringFromIndex)(int))(int) = 0;"),
                "GetStringFromIndex",
            )
            self.assertEqual(
                _extract_local_fnptr_decl_name("    char * (*<T2d0>) (int) * GetStringFromIndex = &cb;"),
                "GetStringFromIndex",
            )
            self.assertIsNone(_extract_local_fnptr_decl_name("    (*GetStringFromIndex)(999);"))
            self.assertIsNone(_extract_local_fnptr_decl_name("    typedef char * (*MsgFn) (int) MsgFn;"))
            self.assertIsNone(_extract_local_fnptr_decl_name("    extern char * GetStringFromIndex (int);"))

            # === (3) Finding 4933442314: Event1E_ DISPLAYFACE single-step slot2 + byte-sized portrait ID ===
            ev_hdr = (
                '#include "global.h"\n#include "event.h"\n'
                '#include "eventscript.h"\n#include "EAstdlib.h"\n'
            )
            # (3a) Exact repro: SVAL(2, 0xFFFF); EvtDisplayFace(0, -1) loads portrait 0xFF -> MUST fail!
            for label, sval_expr, expected_hex in (
                ("sval-0xFFFF", "0xFFFF", "0x00FF"),
                ("sval-neg1", "-1", "0x00FF"),
                ("sval-0x0100", "0x0100", "0x0000"),
                ("direct-0x0100", None, "0x0000"),
            ):
                with self.subTest(case=label):
                    if sval_expr is not None:
                        body = f"    SVAL(2, {sval_expr})\n    EvtDisplayFace(0, -1)\n"
                    else:
                        body = "    EvtDisplayFace(0, 0x0100)\n"
                    src.write_text(
                        ev_hdr + f"const EventScr gFaceTest[] = {{\n{body}    ENDA\n}};\n",
                        encoding="ascii",
                    )
                    with self.assertRaisesRegex(CompiledInputError, f"{expected_hex}.*not an active portrait"):
                        validate_compiled_references(
                            ctx, target_count=3, valid_portrait_ids=frozenset((1, 2))
                        )

            # (3b) Valid slot2 portrait (2 and byte-truncated 0x0102 -> 2), post-resolution -2/-3
            #      sentinels, and unknown uninitialized slot2 ALL pass portrait validation!
            src.write_text(
                ev_hdr
                + "const EventScr gFaceValid[] = {\n"
                + "    EvtDisplayFace(0, -1)\n"
                + "    SVAL(2, 2)\n"
                + "    EvtDisplayFace(0, -1)\n"
                + "    SVAL(2, 0x0102)\n"
                + "    EvtDisplayFace(0, -1)\n"
                + "    SVAL(2, 0xFFFE)\n"
                + "    EvtDisplayFace(0, -1)\n"
                + "    SVAL(2, 0xFFFD)\n"
                + "    EvtDisplayFace(0, -1)\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            validate_compiled_references(
                ctx, target_count=3, valid_portrait_ids=frozenset((1, 2))
            )

            # === (4) ProcessPoolExecutor deterministic collection & PermissionError fallback ===
            pa = work / "pool_a.c"
            pb = work / "pool_b.c"
            pc = work / "pool_c.c"
            pa.write_text('#include "global.h"\nchar *GetStringFromIndex(int); void Fa(void){ GetStringFromIndex(0); }\n', encoding="ascii")
            pb.write_text('#include "global.h"\nchar *GetStringFromIndex(int); void Fb(void){ GetStringFromIndex(1); }\n', encoding="ascii")
            pc.write_text('#include "global.h"\nchar *GetStringFromIndex(int); void Fc(void){ GetStringFromIndex(2); }\n', encoding="ascii")
            pool_ctx = _write_context(
                work / "pool_ctx.json",
                [
                    _unit_dict(self.compiler, logical_source="src/pool_a.c", source_path=pa, object_path=work / "pool_a.o"),
                    _unit_dict(self.compiler, logical_source="src/pool_b.c", source_path=pb, object_path=work / "pool_b.o"),
                    _unit_dict(self.compiler, logical_source="src/pool_c.c", source_path=pc, object_path=work / "pool_c.o"),
                ],
            )
            _, seq_obs = collect_compiled_observations(pool_ctx, max_workers=1)
            _, par_obs = collect_compiled_observations(pool_ctx, max_workers=3)
            self.assertEqual(
                [o["logical_source"] for o in par_obs],
                ["src/pool_a.c", "src/pool_b.c", "src/pool_c.c"],
            )
            self.assertEqual(par_obs, seq_obs)
            with patch.object(_ci, "ProcessPoolExecutor", side_effect=PermissionError("no semaphores")):
                _, fb_obs = collect_compiled_observations(pool_ctx, max_workers=3)
            self.assertEqual(fb_obs, seq_obs)

    def test_pr530_review_6357305567_implicit_zero_inits_and_full_expr_cache_ordering(self):
        """PR #530 review 6357305567: compiler-implied zero init for automatic retained structs/arrays (4934377614) and full-expression execution-order cache/scalar reaching analysis (4934377724)."""
        from scripts.localization.game_catalog.compiled_inputs import collect_compiled_observations

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r6357305567-", dir=ROOT / "build") as td:
            work = Path(td)
            cat_dir = work / "cat"
            cat_dir.mkdir()
            files = _write_minimal_english_set(cat_dir, count=3)
            files["defs"].write_text(
                files["defs"].read_text(encoding="utf-8") + "[.] = 0x1F\n",
                encoding="utf-8",
            )
            ev_dir = work / "events"
            ev_dir.mkdir()
            src = work / "unit.c"
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/unit.c",
                        source_path=src,
                        object_path=work / "unit.o",
                    ),
                ],
            )

            def _pad_helpbox_bytes(total_bytes: int) -> str:
                # Interior 0x1F ([.]) before 'A' is preserved by SetMsgTerminator (1 byte each)
                # and has 0px width in talk font, isolating the exact 0x356 buffer3 storage limit
                # inside HelpBox's 192px x 3-row rendered envelope.
                return ("[.]" * (total_bytes - 1)) + "A"

            def _wrap_ascii(n: int, chunk: int = 16) -> str:
                parts: list[str] = []
                rem = n
                while rem > chunk:
                    parts.append(("A" * (chunk - 1)) + "[LF]")
                    rem -= chunk
                if rem > 0:
                    parts.append("A" * rem)
                return "".join(parts)

            def _write_texts(m0: str, m1: str = "One[X]", m2: str = "Two[X]") -> None:
                files["texts"].write_text(
                    f"#0x0\n{m0}\n## MSG_ONE\n{m1}\n## MSG_002\n{m2}\n",
                    encoding="utf-8",
                )

            def _admit() -> dict:
                return admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    compile_context_path=ctx,
                    event_root_path=ev_dir,
                )

            # === (1) Finding 4934377614: implicit zero initialization in automatic retained structs & arrays ===
            # (1a) Explicit { .mid = 0 } and implicit {}, { 0 }, { .xDisplay = 16 }, and compound literals
            #      must emit equivalent HelpBoxInfo.mid == 0 retained refs & transform requirements.
            hb_hdr = '#include "global.h"\n#include "statscreen.h"\nvoid UseHb(const struct HelpBoxInfo *p);\n'
            for label, body in (
                ("explicit-zero", "struct HelpBoxInfo info = { .mid = 0 }; UseHb(&info);"),
                ("empty-braces", "struct HelpBoxInfo info = {}; UseHb(&info);"),
                ("positional-zero", "struct HelpBoxInfo info = { 0 }; UseHb(&info);"),
                ("partial-xDisplay", "struct HelpBoxInfo info = { .xDisplay = 16 }; UseHb(&info);"),
                ("compound-empty", "UseHb(&(struct HelpBoxInfo){});"),
                ("compound-partial", "UseHb(&(struct HelpBoxInfo){ .xDisplay = 16 });"),
                ("array-trailing-omitted", "struct HelpBoxInfo infos[2] = { { .mid = 1 } }; UseHb(infos);"),
                ("array-empty-braces", "struct HelpBoxInfo infos[2] = {}; UseHb(infos);"),
                ("array-leading-omitted", "struct HelpBoxInfo infos[2] = { [1] = { .mid = 1 } }; UseHb(infos);"),
                ("array-2d-partial", "struct HelpBoxInfo infos[2][2] = { { { .mid = 1 } } }; UseHb(&infos[0][0]);"),
                ("nested-struct-omitted", "struct Outer { struct HelpBoxInfo inner; int x; } o = { .x = 1 }; UseHb(&o.inner);"),
                ("nested-array-partial", "struct OuterA { struct HelpBoxInfo items[2]; int x; } oa = { .items = { { .mid = 1 } } }; UseHb(oa.items);"),
                ("union-empty-braces", "union HbUnion { int x; struct HelpBoxInfo hb; } u = {}; UseHb(&u.hb);"),
            ):
                with self.subTest(case=f"auto-zero-{label}"):
                    src.write_text(f"{hb_hdr}void F(void) {{\n    {body}\n}}\n", encoding="ascii")
                    _, summary = validate_compiled_references(ctx, target_count=3)
                    self.assertIn(0, summary["special_transform_targets"])
                    if "mid = 1" in body:
                        self.assertIn(1, summary["special_transform_targets"])
                    # Valid short message 0 passes admission.
                    _write_texts("Zero[X]")
                    _admit()
                    # Oversized [Tact] payload at message 0 (861B > 0x356) MUST fail admission.
                    _write_texts("[Tact]" + _pad_helpbox_bytes(850) + "[X]")
                    with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                        _admit()
                    # Exact-fit [Tact] payload at message 0 (10 + 843 + 1 == 854 == 0x356) passes.
                    _write_texts("[Tact]" + _pad_helpbox_bytes(843) + "[X]")
                    _admit()

            # (1b) Negative control: fully initialized struct array with non-zero mids does NOT add 0.
            src.write_text(
                hb_hdr
                + "void FullArray(void) {\n"
                + "    struct HelpBoxInfo infos[2] = { { .mid = 1 }, { .mid = 2 } };\n"
                + "    UseHb(infos);\n"
                + "}\n",
                encoding="ascii",
            )
            _, sum_full = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(sum_full["special_transform_targets"], [1, 2])
            _write_texts("[Tact]" + _wrap_ascii(850) + "[X]")
            _admit()

            # (1c) Static/global .bss & partial .rodata HelpBoxInfo parity with automatic zero-init.
            for label, decl in (
                ("global-bss-empty", "struct HelpBoxInfo gHbZero = {};"),
                ("global-bss-tentative", "struct HelpBoxInfo gHbTentative;"),
                ("global-rodata-partial", "const struct HelpBoxInfo gHbPartial = { .xDisplay = 10 };"),
                ("global-rodata-arr-partial", "const struct HelpBoxInfo gHbArr[2] = { { .mid = 1 } };"),
            ):
                with self.subTest(case=f"static-zero-{label}"):
                    src.write_text(f"{hb_hdr}{decl}\n", encoding="ascii")
                    _, sum_st = validate_compiled_references(ctx, target_count=3)
                    self.assertIn(0, sum_st["special_transform_targets"])
                    _write_texts("[Tact]" + _pad_helpbox_bytes(850) + "[X]")
                    with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                        _admit()

            # (1d) Other retained struct schemas: ItemData, PopupInstruction, MenuItemDef, message-array fields,
            #      anonymous nested structs, and bitfield retained fields.
            src.write_text(
                '#include "global.h"\n#include "bmitem.h"\n'
                "void AutoItem(void) {\n"
                "    struct ItemData it = {};\n"
                "    struct ItemData arr[2] = { { .nameTextId = 1 } };\n"
                "    (void)it; (void)arr;\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_item = validate_compiled_references(ctx, target_count=3)
            self.assertIn(0, sum_item["item_name_targets"])
            self.assertIn(1, sum_item["item_name_targets"])

            src.write_text(
                '#include "global.h"\n#include "popup.h"\n'
                "void AutoPopup(void) {\n"
                "    struct PopupInstruction empty_p = {};\n"
                "    struct PopupInstruction msg_omitted = { .opcode = 6 };\n"
                "    (void)empty_p; (void)msg_omitted;\n"
                "}\n",
                encoding="ascii",
            )
            _, obs_pop = collect_compiled_observations(ctx)
            pop_fields = [
                (rf["struct"], rf["field"], rf["value"])
                for rf in obs_pop[0]["retained_fields"]
            ]
            self.assertIn(("PopupInstruction", "data", 0), pop_fields)
            # Empty PopupInstruction alone (opcode == 0 != POPUP_OP_MSG) emits no retained message ref.
            src.write_text(
                '#include "global.h"\n#include "popup.h"\n'
                "void AutoPopupEmpty(void) {\n"
                "    struct PopupInstruction empty_p[2] = {};\n"
                "    (void)empty_p;\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_pop_empty = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(sum_pop_empty["retained_field_count"], 0)

            src.write_text(
                '#include "global.h"\n#include "uimenu.h"\n'
                "int ExpansionMapMenuItem_Draw(struct MenuProc *m, struct MenuItemProc *mi);\n"
                "void AutoMenu(void) {\n"
                "    struct MenuItemDef exp_row = { .onDraw = ExpansionMapMenuItem_Draw, .nameMsgId = 999 };\n"
                "    struct MenuItemDef std_row = {};\n"
                "    (void)exp_row; (void)std_row;\n"
                "}\n",
                encoding="ascii",
            )
            _, obs_menu = collect_compiled_observations(ctx)
            menu_vals = {(rf["field"], rf["value"]) for rf in obs_menu[0]["retained_fields"]}
            self.assertEqual(menu_vals, {("nameMsgId", 0), ("helpMsgId", 0)})

            src.write_text(
                '#include "global.h"\n'
                "struct WithMsgArr { u16 msgId[3]; int y; };\n"
                "struct AnonMsgWrap { struct { u16 msgId; u16 other; }; int k; };\n"
                "struct BitMsg { u16 x : 4; u16 msgId : 12; };\n"
                "void AutoOtherSchemas(void) {\n"
                "    struct WithMsgArr wa = { .msgId = { [1] = 2 } };\n"
                "    struct AnonMsgWrap aw = { .other = 5 };\n"
                "    struct BitMsg bm = { .x = 1 };\n"
                "    (void)wa; (void)aw; (void)bm;\n"
                "}\n",
                encoding="ascii",
            )
            _, obs_other = collect_compiled_observations(ctx)
            other_pairs = {(rf["struct"], rf["field"], rf["value"]) for rf in obs_other[0]["retained_fields"]}
            self.assertIn(("WithMsgArr", "msgId[0]", 0), other_pairs)
            self.assertIn(("WithMsgArr", "msgId[1]", 2), other_pairs)
            self.assertIn(("WithMsgArr", "msgId[2]", 0), other_pairs)
            self.assertIn(("BitMsg", "msgId", 0), other_pairs)
            self.assertTrue(
                any(rf["field"] == "msgId" and rf["value"] == 0 and rf["struct"] not in ("WithMsgArr", "BitMsg")
                    for rf in obs_other[0]["retained_fields"])
            )

            # === (2) Finding 4934377724: execution-order / full-expression cache & scalar reaching analysis ===
            # (2a) Exact repro: nested GetStringFromIndex(1) in outer GetStringFromIndex((..., 2)) must NOT kill 2!
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "char *NestedComma(void) {\n"
                "    GetStringFromIndex((GetStringFromIndex(1), 2));\n"
                "    return StringInsertSpecialPrefixIfNeeded();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_nested = validate_compiled_references(ctx, target_count=3)
            self.assertIn(2, sum_nested["special_transform_targets"])
            # Oversized [Tact] in message 2 MUST fail admission!
            _write_texts("Zero[X]", "One[X]", "[Tact]" + _wrap_ascii(850) + "[X]")
            with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                _admit()
            # Exact-fit [Tact] in message 2 passes!
            _write_texts("Zero[X]", "One[X]", "[Tact]" + _wrap_ascii(843) + "[X]")
            _admit()

            # (2b) Same nested-lookup protection across ByCtrl, StrInsertTact, and GetStringTextBox!
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixByCtrl(void);\n"
                "char *NestedByCtrl(void) {\n"
                "    GetStringFromIndex((GetStringFromIndex(1), 2));\n"
                "    return StringInsertSpecialPrefixByCtrl();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_nbc = validate_compiled_references(ctx, target_count=3)
            self.assertIn(2, sum_nbc["unconditional_special_transform_targets"])
            _write_texts("Zero[X]", "One[X]", _wrap_ascii(854) + "[X]")
            with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                _admit()

            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StrInsertTact(void);\n"
                "char *NestedTact(void) {\n"
                "    GetStringFromIndex((GetStringFromIndex(1), 2));\n"
                "    return StrInsertTact();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_nt = validate_compiled_references(ctx, target_count=3)
            self.assertIn(2, sum_nt["tact_transform_targets"])
            _write_texts("Zero[X]", "One[X]", _wrap_ascii(256) + "[X]")
            with self.assertRaisesRegex(GameCatalogError, "0x100|Tact"):
                _admit()

            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "void GetStringTextBox(const char *str, int *w, int *h);\n"
                "void NestedBox(int *w, int *h) {\n"
                "    GetStringFromIndex((GetStringFromIndex(1), 2));\n"
                "    GetStringTextBox(0, w, h);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_nbox = validate_compiled_references(ctx, target_count=3)
            self.assertIn(2, sum_nbox["special_transform_targets"])

            # (2c) Unsequenced sibling arguments retain BOTH messages 1 and 2!
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "void Helper(char *a, char *b);\n"
                "char *UnsequencedArgs(void) {\n"
                "    Helper(GetStringFromIndex(1), GetStringFromIndex(2));\n"
                "    return StringInsertSpecialPrefixIfNeeded();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_unseq = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, sum_unseq["special_transform_targets"])
            self.assertIn(2, sum_unseq["special_transform_targets"])
            _write_texts("Zero[X]", "[Tact]" + _wrap_ascii(850) + "[X]", "Two[X]")
            with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                _admit()
            _write_texts("Zero[X]", "One[X]", "[Tact]" + _wrap_ascii(850) + "[X]")
            with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                _admit()

            # (2d) Consumer and write as unsequenced sibling arguments (either order) & unsequenced
            #      aggregate initializer & conditional ternary comma after `;,`.
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "void Helper(char *a, char *b);\n"
                "void ConsumerBeforeUnseqWrite(void) {\n"
                "    Helper(StringInsertSpecialPrefixIfNeeded(), GetStringFromIndex(1));\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_cbw = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, sum_cbw["special_transform_targets"])

            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "void Helper(char *a, char *b);\n"
                "void UnseqWriteDoesNotKillPrior(void) {\n"
                "    GetStringFromIndex(1);\n"
                "    Helper(GetStringFromIndex(2), StringInsertSpecialPrefixIfNeeded());\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_uwd = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, sum_uwd["special_transform_targets"])
            self.assertIn(2, sum_uwd["special_transform_targets"])

            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "int IntOf(char *s);\n"
                "struct Pair { int a; int b; };\n"
                "char *UnseqInit(void) {\n"
                "    struct Pair p = { .a = IntOf(GetStringFromIndex(1)), .b = IntOf(GetStringFromIndex(2)) };\n"
                "    (void)p;\n"
                "    return StringInsertSpecialPrefixIfNeeded();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_uinit = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, sum_uinit["special_transform_targets"])
            self.assertIn(2, sum_uinit["special_transform_targets"])

            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "void SideEffect(void);\n"
                "char *TernaryComma(int cond) {\n"
                "    GetStringFromIndex(1);\n"
                "    cond ? (SideEffect(), GetStringFromIndex(2)) : (char *)0;\n"
                "    return StringInsertSpecialPrefixIfNeeded();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_tcomma = validate_compiled_references(ctx, target_count=3)
            self.assertIn(1, sum_tcomma["special_transform_targets"])
            self.assertIn(2, sum_tcomma["special_transform_targets"])

            # (2e) Sequential unconditional overwrite control: separate-statement write 2 STILL kills 1!
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "char *SeqOverwrite(void) {\n"
                "    GetStringFromIndex(1);\n"
                "    GetStringFromIndex(2);\n"
                "    return StringInsertSpecialPrefixIfNeeded();\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_seq = validate_compiled_references(ctx, target_count=3)
            self.assertNotIn(1, sum_seq["special_transform_targets"])
            self.assertIn(2, sum_seq["special_transform_targets"])
            _write_texts("Zero[X]", "[Tact]" + _wrap_ascii(850) + "[X]", "Two[X]")
            _admit()
            _write_texts("Zero[X]", "One[X]", "[Tact]" + _wrap_ascii(850) + "[X]")
            with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                _admit()

            # Consumer strictly inside outer write's argument (no loop) executes BEFORE outer write.
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *StringInsertSpecialPrefixIfNeeded(void);\n"
                "void ConsumerInWriteArg(void) {\n"
                "    GetStringFromIndex((StringInsertSpecialPrefixIfNeeded(), 2));\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_ciw = validate_compiled_references(ctx, target_count=3)
            self.assertNotIn(2, sum_ciw["special_transform_targets"])

            # (2f) Sibling scalar reaching-definition kill soundness: nested `id = 1` inside
            #      `id = ComputeBadId(id = 1)` must NOT kill the outer unresolved assignment,
            #      and intra-expression `GetStringFromIndex((id = 99, id))` must fail closed!
            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "int ComputeBadId(int x);\n"
                "void NestedScalarKillBug(void) {\n"
                "    int id = 0;\n"
                "    id = ComputeBadId(id = 1);\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "reassigned scalar id"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "void IntraExprScalarDef(void) {\n"
                "    int id = 1;\n"
                "    GetStringFromIndex((id = 99, id));\n"
                "}\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "99.*outside the active message set"):
                validate_compiled_references(ctx, target_count=3)

            src.write_text(
                '#include "global.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "void SeqScalarOverwrite(void) {\n"
                "    int id = 99;\n"
                "    id = 1;\n"
                "    GetStringFromIndex(id);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_sc_ok = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(sum_sc_ok["direct_call_count"], 1)

    def test_pr530_review_6358167574_dest_buffer_limits_textbox_cache_and_observe_all(self):
        """PR #530 review 6358167574: destination buffer capacities (4935106047), GetStringTextBox active-cache-only transform semantics (4935106183), and parallel observe-all."""
        import os
        import time
        from scripts.localization.game_catalog.build import (
            _dest_buffer_limit_for_target,
            _parse_dest_buffer_limit_entries,
            _parse_dest_buffer_limits,
            _validate_final_catalog_payloads,
        )
        from scripts.localization.game_catalog.compiled_inputs import observe_all_units
        from scripts.localization.game_catalog.constants import FALLBACK_KIND_NONE
        from scripts.localization.game_catalog.control_streams import (
            CONTROL_DOMAIN_FE8U,
            load_portrait_operand_map,
        )
        from scripts.localization.game_catalog.model import (
            EnglishSourceEntry,
            EntryPayloadMeta,
            LocaleCatalogBundle,
        )

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r6358167574-", dir=ROOT / "build") as td:
            work = Path(td)
            cat_dir = work / "cat"
            cat_dir.mkdir()
            files = _write_minimal_english_set(cat_dir, count=3)
            ev_dir = work / "events"
            ev_dir.mkdir()
            src = work / "unit.c"
            src2 = work / "unit2.c"
            src2.write_text('#include "global.h"\nchar gExtBuf[12];\n', encoding="ascii")
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/unit.c",
                        source_path=src,
                        object_path=work / "unit.o",
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/unit2.c",
                        source_path=src2,
                        object_path=work / "unit2.o",
                    ),
                ],
            )

            def _write_texts(m0: str = "Zero[X]", m1: str = "One[X]", m2: str = "Two[X]") -> None:
                files["texts"].write_text(
                    f"#0x0\n{m0}\n## MSG_ONE\n{m1}\n## MSG_002\n{m2}\n",
                    encoding="utf-8",
                )

            def _admit() -> dict:
                return admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    compile_context_path=ctx,
                    event_root_path=ev_dir,
                )

            # === (1) Finding 4935106047: Destination buffer capacities ===
            # (1a) Direct GetStringFromIndexInBufferWithLimit(1, buf, 20):
            #      19 ASCII chars + NUL (20 B <= 20 B) PASSES; 20 ASCII chars + NUL (21 B > 20 B) FAILS!
            src.write_text(
                '#include "global.h"\n'
                "void DirectLimit20(char *buf) {\n"
                "    GetStringFromIndexInBufferWithLimit(1, buf, 20);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_dir20 = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(sum_dir20["dest_buffer_limits"]["0x0001"][0], 20)
            self.assertIn("DirectLimit20", sum_dir20["dest_buffer_limits"]["0x0001"][1])
            _write_texts(m1=("A" * 19) + "[X]")
            _admit()
            _write_texts(m1=("A" * 20) + "[X]")
            with self.assertRaisesRegex(
                GameCatalogError,
                r"21 bytes including NUL.*destination buffer capacity 20 bytes.*DirectLimit20",
            ):
                _admit()

            # (1b) Field-backed GetStringFromIndexInBufferWithLimit(cls->nameTextId, (char *)str, sizeof(str))
            #      (mirrors src/classchg-sel.c:LoadClassReelFontPalette with s8 str[20]):
            src.write_text(
                '#include "global.h"\n'
                '#include "bmunit.h"\n'
                "const struct ClassData gTestClasses[2] = {\n"
                "    { .nameTextId = 1 },\n"
                "    { .nameTextId = 2 },\n"
                "};\n"
                "void LoadClassReelFontPalette_Like(const struct ClassData *cls) {\n"
                "    s8 str[20];\n"
                "    GetStringFromIndexInBufferWithLimit(cls->nameTextId, (char *)str, (u32)sizeof(str));\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_cls = validate_compiled_references(ctx, target_count=3)
            self.assertEqual(sum_cls["dest_buffer_limits"]["0x0001"][0], 20)
            self.assertEqual(sum_cls["dest_buffer_limits"]["0x0002"][0], 20)
            self.assertIn("LoadClassReelFontPalette_Like", sum_cls["dest_buffer_limits"]["0x0001"][1])
            # 19 narrow ASCII + NUL = 20 bytes fits both s8 str[20] and 64px class_name_64 width.
            _write_texts(m1=("i" * 19) + "[X]", m2=("l" * 19) + "[X]")
            _admit()
            # 20 narrow ASCII + NUL = 21 bytes fails admission on destination buffer capacity!
            _write_texts(m1=("i" * 19) + "[X]", m2=("l" * 20) + "[X]")
            with self.assertRaisesRegex(
                GameCatalogError,
                r"0x0002.*21 bytes including NUL.*destination buffer capacity 20 bytes.*LoadClassReelFontPalette_Like",
            ):
                _admit()

            # (1c) Siblings: fixed-size dst array in GetStringFromIndexInBuffer, struct member dst,
            #      cross-TU extern array dst, static const limit scalar, smaller dst than explicit limit,
            #      and array-backed message IDs!
            src.write_text(
                '#include "global.h"\n'
                "extern char gExtBuf[];\n"
                "struct TeamRow { char name[14]; };\n"
                "static const u32 kCap = 18;\n"
                "static const u16 sTableIds[2] = { 1, 2 };\n"
                "void Siblings(struct TeamRow *row, char *dyn, int i) {\n"
                "    char local16[16];\n"
                "    char small15[15];\n"
                "    GetStringFromIndexInBuffer(0, local16);\n"
                "    GetStringFromIndexInBuffer(1, gExtBuf);\n"
                "    GetStringFromIndexInBuffer(2, row->name);\n"
                "    GetStringFromIndexInBufferWithLimit(0, small15, 32);\n"
                "    GetStringFromIndexInBufferWithLimit(sTableIds[i], dyn, kCap);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_sib = validate_compiled_references(ctx, target_count=3)
            # target 0: min(local16=16, min(small15=15, 32)=15) = 15
            self.assertEqual(sum_sib["dest_buffer_limits"]["0x0000"][0], 15)
            # target 1: min(gExtBuf=12, kCap=18) = 12
            self.assertEqual(sum_sib["dest_buffer_limits"]["0x0001"][0], 12)
            # target 2: min(row->name=14, kCap=18) = 14
            self.assertEqual(sum_sib["dest_buffer_limits"]["0x0002"][0], 14)
            _write_texts(m0=("X" * 14) + "[X]", m1=("Y" * 11) + "[X]", m2=("Z" * 13) + "[X]")
            _admit()
            _write_texts(m0=("X" * 14) + "[X]", m1=("Y" * 12) + "[X]", m2=("Z" * 13) + "[X]")
            with self.assertRaisesRegex(GameCatalogError, r"0x0001.*13 bytes including NUL.*capacity 12 bytes"):
                _admit()

            # (1d) Localized catalog enforcement + static locale-guard exclusion (mirrors src/bmsave-multiarena.c):
            src.write_text(
                '#include "global.h"\n'
                "static const char sJa0[] = \"A\";\n"
                "static const char sJa1[] = \"B\";\n"
                "static const char *const sJaNames[2] = { sJa0, sJa1 };\n"
                "static const char *GetJaOverride(int i) {\n"
                "    switch (ExpansionLocale_GetCurrent()) {\n"
                "    case EXPANSION_LOCALE_JA:\n"
                "        return sJaNames[i];\n"
                "    default:\n"
                "        return 0;\n"
                "    }\n"
                "}\n"
                "void GuardedSave(int i, char *buf32) {\n"
                "    char rank_name[18];\n"
                "    const char *ov = GetJaOverride(i);\n"
                "    if (ov != 0) {\n"
                "        (void)ov;\n"
                "    } else {\n"
                "        GetStringFromIndexInBufferWithLimit(1, rank_name, (u32)sizeof(rank_name));\n"
                "    }\n"
                "    GetStringFromIndexInBufferWithLimit(1, buf32, 32);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_loc = validate_compiled_references(ctx, target_count=3)
            parsed_limits = _parse_dest_buffer_limits(sum_loc["dest_buffer_limits"])
            parsed_entries = _parse_dest_buffer_limit_entries(sum_loc["dest_buffer_limit_entries"])
            # EN and FR enforce 18B; JA bypasses the 18B branch and enforces 32B!
            self.assertEqual(_dest_buffer_limit_for_target(1, "en", parsed_limits, parsed_entries)[0], 18)
            self.assertEqual(_dest_buffer_limit_for_target(1, "fr", parsed_limits, parsed_entries)[0], 18)
            self.assertEqual(_dest_buffer_limit_for_target(1, "ja", parsed_limits, parsed_entries)[0], 32)
            pmap = load_portrait_operand_map()
            en_ents = (
                EnglishSourceEntry(
                    target_id=0, definition=None, source_text="Z", message_text="Z", encoded_bytes=b"Z\x00"
                ),
                EnglishSourceEntry(
                    target_id=1,
                    definition=None,
                    source_text="A" * 17,
                    message_text="A" * 17,
                    encoded_bytes=(b"A" * 17) + b"\x00",
                ),
            )
            def _loc_entry(tid: int, txt: str) -> EntryPayloadMeta:
                return EntryPayloadMeta(
                    target_id=tid,
                    mapping_source_kind="authored",
                    mapping_source={},
                    locale_provider_kind="authored",
                    control_domain=CONTROL_DOMAIN_FE8U,
                    source_text=txt,
                    encoded_bytes=txt.encode("utf-8") + b"\x00",
                    fallback_kind=FALLBACK_KIND_NONE,
                    fallback_reason=None,
                    note=None,
                )

            # JA payload of 22 bytes fits JA's 32B limit (18B excluded for JA):
            ja_ok_bundle = LocaleCatalogBundle(
                locale="ja",
                entries=(_loc_entry(0, "Z"), _loc_entry(1, "A" * 21)),
                catalog=None,
            )
            _validate_final_catalog_payloads(
                locale_bundles=(ja_ok_bundle,),
                english_entries=en_ents,
                portrait_map=pmap,
                font_root_path=ROOT,
                max_storage_bytes=4096,
                dest_buffer_limits=parsed_limits,
                dest_buffer_limit_entries=parsed_entries,
            )
            # JA payload of 33 bytes (> 32B) MUST be rejected by _validate_final_catalog_payloads!
            ja_ovf_bundle = LocaleCatalogBundle(
                locale="ja",
                entries=(_loc_entry(0, "Z"), _loc_entry(1, "A" * 32)),
                catalog=None,
            )
            with self.assertRaisesRegex(GameCatalogError, r"ja target 0x0001.*33 bytes including NUL.*capacity 32 bytes"):
                _validate_final_catalog_payloads(
                    locale_bundles=(ja_ovf_bundle,),
                    english_entries=en_ents,
                    portrait_map=pmap,
                    font_root_path=ROOT,
                    max_storage_bytes=4096,
                    dest_buffer_limits=parsed_limits,
                    dest_buffer_limit_entries=parsed_entries,
                )
            # FR payload of 19 bytes (> 18B) MUST be rejected!
            fr_ovf_bundle = LocaleCatalogBundle(
                locale="fr",
                entries=(_loc_entry(0, "Z"), _loc_entry(1, "A" * 18)),
                catalog=None,
            )
            with self.assertRaisesRegex(GameCatalogError, r"fr target 0x0001.*19 bytes including NUL.*capacity 18 bytes"):
                _validate_final_catalog_payloads(
                    locale_bundles=(fr_ovf_bundle,),
                    english_entries=en_ents,
                    portrait_map=pmap,
                    font_root_path=ROOT,
                    max_storage_bytes=4096,
                    dest_buffer_limits=parsed_limits,
                    dest_buffer_limit_entries=parsed_entries,
                )

            # === (2) Finding 4935106183: GetStringTextBox transforms ONLY the active cache ===
            for label, body in (
                (
                    "separate-buf-stmt",
                    "char buf[2048];\n"
                    "GetStringFromIndex(1);\n"
                    "GetStringFromIndexInBuffer(2, buf);\n"
                    "GetStringTextBox(buf, w, h);\n",
                ),
                (
                    "inline-inbuffer-arg",
                    "char buf[2048];\n"
                    "GetStringFromIndex(1);\n"
                    "GetStringTextBox(GetStringFromIndexInBufferWithLimit(2, buf, (u32)sizeof(buf)), w, h);\n",
                ),
            ):
                with self.subTest(case=label):
                    src.write_text(
                        '#include "global.h"\n'
                        "void GetStringTextBox(const char *str, int *w, int *h);\n"
                        "void MeasureSeparateBuf(int *w, int *h) {\n"
                        + body
                        + "}\n",
                        encoding="ascii",
                    )
                    _, sum_tb = validate_compiled_references(ctx, target_count=3)
                    self.assertIn(1, sum_tb["special_transform_targets"])
                    self.assertNotIn(2, sum_tb["special_transform_targets"])
                    self.assertEqual(sum_tb["dest_buffer_limits"]["0x0002"][0], 2048)
                    # Message 2 (separate buffer, NOT active cache) with [Tact] + >0x356 wrapped bytes (<= 2048) PASSES!
                    wrapped_930 = "[LF]".join(["A" * 30] * 30)
                    _write_texts(m1="Short[X]", m2="[Tact]" + wrapped_930 + "[X]")
                    _admit()
                    # Message 1 (in active cache) with [Tact] + >0x356 wrapped bytes MUST FAIL!
                    _write_texts(m1="[Tact]" + wrapped_930 + "[X]", m2="Short[X]")
                    with self.assertRaisesRegex(GameCatalogError, "0x356|transform"):
                        _admit()
                    # Message 2 exceeding its own 2048-byte destination buffer STILL fails on buffer capacity!
                    wrapped_2048 = "[LF]".join(["A" * 30] * 66) + "[LF]AA"
                    _write_texts(m1="Short[X]", m2=wrapped_2048 + "[X]")
                    with self.assertRaisesRegex(GameCatalogError, r"2049 bytes including NUL.*capacity 2048 bytes"):
                        _admit()

            # === (3) Parallel observe-all batching, warm reuse, and merged depfile invalidation ===
            inc_h = work / "shared_obs.h"
            inc_h.write_text("#define SHARED_ID 1\n", encoding="ascii")
            src.write_text(
                f'#include "global.h"\n#include "{inc_h}"\n'
                "void U1(void) { GetStringFromIndex(SHARED_ID); }\n",
                encoding="ascii",
            )
            src2.write_text(
                '#include "global.h"\n'
                "void U2(void) { GetStringFromIndex(2); }\n",
                encoding="ascii",
            )
            stamp = work / "obs.stamp"
            merged_dep = work / "obs.d"
            r_cold = observe_all_units(
                ctx, stamp_path=stamp, depfile_path=merged_dep, max_workers=2
            )
            self.assertEqual(r_cold, {"unit_count": 2, "reused_count": 0, "refreshed_count": 2})
            self.assertTrue(stamp.is_file())
            self.assertTrue(merged_dep.is_file())
            self.assertIn(str(inc_h), merged_dep.read_text(encoding="utf-8"))
            self.assertTrue((work / "unit.textobs.json").is_file())
            self.assertTrue((work / "unit2.textobs.json").is_file())

            # Warm second run reuses both units without recompiling either!
            r_warm = observe_all_units(
                ctx, stamp_path=stamp, depfile_path=merged_dep, max_workers=2
            )
            self.assertEqual(r_warm, {"unit_count": 2, "reused_count": 2, "refreshed_count": 0})

            # Editing shared_obs.h (included ONLY by unit.c) refreshes ONLY unit.c!
            future_ns = time.time_ns() + 2_000_000_000
            inc_h.write_text("#define SHARED_ID 2\n", encoding="ascii")
            os.utime(inc_h, ns=(future_ns, future_ns))
            r_inc = observe_all_units(
                ctx, stamp_path=stamp, depfile_path=merged_dep, max_workers=2
            )
            self.assertEqual(r_inc, {"unit_count": 2, "reused_count": 1, "refreshed_count": 1})

    def test_pr530_review_6359502758_indexed_dest_capacity_and_fallback_substitution_bounds(self):
        """PR #530 review 6359502758: dynamic indexed/offset destination fail-closed (4936228670) and English-fallback localized substitution bounds (4936228737)."""
        from scripts.localization.game_catalog.build import _validate_final_catalog_payloads
        from scripts.localization.game_catalog.constants import (
            FALLBACK_KIND_EXPLICIT_ENGLISH,
            FALLBACK_KIND_NONE,
        )
        from scripts.localization.game_catalog.control_streams import (
            CONTROL_DOMAIN_FE8U,
            ITEM_ARTICLE_JUNA_FRUIT,
            load_portrait_operand_map,
        )
        from scripts.localization.game_catalog.model import (
            EnglishSourceEntry,
            EntryPayloadMeta,
            LocaleCatalogBundle,
        )

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r6359502758-", dir=ROOT / "build") as td:
            work = Path(td)
            cat_dir = work / "cat"
            cat_dir.mkdir()
            files = _write_minimal_english_set(cat_dir, count=3)
            ev_dir = work / "events"
            ev_dir.mkdir()
            src = work / "unit.c"
            src2 = work / "unit2.c"
            src2.write_text(
                '#include "global.h"\n'
                "char gBuf[20];\n"
                "char gBufComplete[20];\n"
                "char gRows[4][20];\n",
                encoding="ascii",
            )
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/unit.c",
                        source_path=src,
                        object_path=work / "unit.o",
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/unit2.c",
                        source_path=src2,
                        object_path=work / "unit2.o",
                    ),
                ],
            )

            def _write_texts(m0: str = "Zero[X]", m1: str = "One[X]", m2: str = "Two[X]") -> None:
                files["texts"].write_text(
                    f"#0x0\n{m0}\n## MSG_ONE\n{m1}\n## MSG_002\n{m2}\n",
                    encoding="utf-8",
                )

            def _admit() -> dict:
                return admit_english_catalog(
                    english_texts_path=files["texts"],
                    english_definitions_path=files["defs"],
                    target_header_path=files["header"],
                    compile_context_path=ctx,
                    event_root_path=ev_dir,
                )

            # === (1) Finding 4936228670: Indexed/offset destination buffer capacity ===
            # (1a) Intra-unit constant indices & row subarray: exact remaining capacities!
            for label, decls, call_stmt, expected_cap in (
                ("local-idx0", "char buf[20];", "GetStringFromIndexInBuffer(1, &buf[0]);", 20),
                ("local-idx5", "char buf[20];", "GetStringFromIndexInBuffer(1, &buf[5]);", 15),
                ("local-add5", "char buf[20];", "GetStringFromIndexInBuffer(1, buf + 5);", 15),
                ("local-ptr-idx5", "char buf[20]; char *p = &buf[5];", "GetStringFromIndexInBuffer(1, p);", 15),
                ("local-ptr-add5", "char buf[20]; char *p = buf;", "GetStringFromIndexInBuffer(1, &p[5]);", 15),
                ("local-rows-subarray", "char rows[4][20];", "GetStringFromIndexInBuffer(1, rows[i]);", 20),
                ("local-rows-idx0", "char rows[4][20];", "GetStringFromIndexInBuffer(1, &rows[i][0]);", 20),
                ("local-rows-idx5", "char rows[4][20];", "GetStringFromIndexInBuffer(1, &rows[i][5]);", 15),
                ("local-rows-add5", "char rows[4][20];", "GetStringFromIndexInBuffer(1, rows[i] + 5);", 15),
                ("member-idx5", "", "GetStringFromIndexInBuffer(1, &s->name[5]);", 15),
                ("member-rows-subarray", "", "GetStringFromIndexInBuffer(1, s->rows[i]);", 20),
                ("extern-complete-idx0", "", "GetStringFromIndexInBuffer(1, &gBufComplete[0]);", 20),
                ("extern-complete-idx5", "", "GetStringFromIndexInBuffer(1, &gBufComplete[5]);", 15),
                ("extern-incomplete-idx0", "", "GetStringFromIndexInBuffer(1, &gBuf[0]);", 20),
                ("extern-incomplete-idx5", "", "GetStringFromIndexInBuffer(1, &gBuf[5]);", 15),
                ("extern-incomplete-add5", "", "GetStringFromIndexInBuffer(1, gBuf + 5);", 15),
                ("extern-rows-subarray", "", "GetStringFromIndexInBuffer(1, gRows[i]);", 20),
                ("extern-rows-idx5", "", "GetStringFromIndexInBuffer(1, &gRows[i][5]);", 15),
            ):
                with self.subTest(case=label):
                    src.write_text(
                        '#include "global.h"\n'
                        "extern char gBuf[];\n"
                        "extern char gBufComplete[20];\n"
                        "extern char gRows[][20];\n"
                        "struct S { char name[20]; char rows[4][20]; };\n"
                        "void F(int i, struct S *s) {\n"
                        f"    {decls}\n"
                        f"    {call_stmt}\n"
                        "}\n",
                        encoding="ascii",
                    )
                    _, summary = validate_compiled_references(ctx, target_count=3)
                    self.assertEqual(summary["dest_buffer_limits"]["0x0001"][0], expected_cap)
                    # Exact capacity - 1 chars + NUL passes; capacity chars + NUL fails!
                    _write_texts(m1=("A" * (expected_cap - 1)) + "[X]")
                    _admit()
                    _write_texts(m1=("A" * expected_cap) + "[X]")
                    with self.assertRaisesRegex(
                        GameCatalogError,
                        rf"0x0001.*{expected_cap + 1} bytes including NUL.*capacity {expected_cap} bytes",
                    ):
                        _admit()

            # (1b) Adversarial: unknown/non-constant final element index or offset MUST FAIL CLOSED
            #      for intra-unit, struct member, pointer alias, complete extern, and incomplete cross-TU join!
            _write_texts(m1="A[X]")
            for label, decls, call_stmt in (
                ("local-dynamic-idx", "char buf[20];", "GetStringFromIndexInBuffer(1, &buf[i]);"),
                ("local-dynamic-idx-with-limit", "char buf[20];", "GetStringFromIndexInBufferWithLimit(1, &buf[i], 10);"),
                ("local-dynamic-add", "char buf[20];", "GetStringFromIndexInBuffer(1, buf + i);"),
                ("local-neg-idx", "char buf[20];", "GetStringFromIndexInBuffer(1, &buf[-1]);"),
                ("local-neg-add", "char buf[20];", "GetStringFromIndexInBuffer(1, buf - 1);"),
                ("local-ternary-dynamic", "char buf[20];", "GetStringFromIndexInBuffer(1, i ? buf : &buf[i]);"),
                ("local-ptr-dynamic-idx", "char buf[20]; char *p = &buf[i];", "GetStringFromIndexInBuffer(1, p);"),
                ("local-ptr-dynamic-add", "char buf[20]; char *p = buf;", "GetStringFromIndexInBuffer(1, &p[i]);"),
                ("local-ptr-mutated", "char buf[20]; char *p = buf; p++;", "GetStringFromIndexInBuffer(1, p);"),
                ("local-ptr-self-shift", "char buf[20]; char *p = buf; p = p + 1;", "GetStringFromIndexInBuffer(1, p);"),
                ("local-rows-dynamic-col", "char rows[4][20];", "GetStringFromIndexInBuffer(1, &rows[i][j]);"),
                ("local-rows-dynamic-add", "char rows[4][20];", "GetStringFromIndexInBuffer(1, rows[i] + j);"),
                ("member-dynamic-idx", "", "GetStringFromIndexInBuffer(1, &s->name[i]);"),
                ("member-dynamic-add", "", "GetStringFromIndexInBuffer(1, s->name + i);"),
                ("member-rows-dynamic-col", "", "GetStringFromIndexInBuffer(1, &s->rows[i][j]);"),
                ("extern-complete-dynamic-idx", "", "GetStringFromIndexInBuffer(1, &gBufComplete[i]);"),
                ("extern-complete-dynamic-add", "", "GetStringFromIndexInBuffer(1, gBufComplete + i);"),
                ("extern-incomplete-dynamic-idx", "", "GetStringFromIndexInBuffer(1, &gBuf[i]);"),
                ("extern-incomplete-dynamic-add", "", "GetStringFromIndexInBuffer(1, gBuf + i);"),
                ("extern-incomplete-neg-idx", "", "GetStringFromIndexInBuffer(1, &gBuf[-1]);"),
                ("extern-rows-dynamic-col", "", "GetStringFromIndexInBuffer(1, &gRows[i][j]);"),
                ("extern-rows-dynamic-add", "", "GetStringFromIndexInBuffer(1, gRows[i] + j);"),
                ("param-msgid-local-dynamic-idx", "char buf[20];", "GetStringFromIndexInBuffer(msgId, &buf[i]);"),
                ("param-msgid-extern-dynamic-idx", "", "GetStringFromIndexInBuffer(msgId, &gBuf[i]);"),
            ):
                with self.subTest(adversarial=label):
                    src.write_text(
                        '#include "global.h"\n'
                        "extern char gBuf[];\n"
                        "extern char gBufComplete[20];\n"
                        "extern char gRows[][20];\n"
                        "struct S { char name[20]; char rows[4][20]; };\n"
                        "void F(int msgId, int i, int j, struct S *s) {\n"
                        f"    {decls}\n"
                        f"    {call_stmt}\n"
                        "}\n",
                        encoding="ascii",
                    )
                    with self.assertRaisesRegex(
                        CompiledInputError,
                        r"cannot establish remaining capacity|negative|out-of-range",
                    ):
                        validate_compiled_references(ctx, target_count=3)
                    with self.assertRaises(GameCatalogError):
                        _admit()

            # (1c) Array of buffer pointers (`char *ptrs[4]`) is NOT a byte-array destination buffer!
            src.write_text(
                '#include "global.h"\n'
                "void PtrArray(char *ptrs[4], int i) {\n"
                "    char *localPtrs[4];\n"
                "    localPtrs[0] = ptrs[0];\n"
                "    GetStringFromIndexInBuffer(1, localPtrs[i]);\n"
                "}\n",
                encoding="ascii",
            )
            _, sum_ptrs = validate_compiled_references(ctx, target_count=3)
            self.assertNotIn("0x0001", sum_ptrs["dest_buffer_limits"])

            # === (2) Finding 4936228737: English-fallback entries enforce current locale substitution bounds ===
            pmap = load_portrait_operand_map()
            # Target 0: character name ("Eirika" = 6B EN, vs longer JA translation)
            # Target 1: item name ("Rapier" = 6B EN, vs longer JA translation)
            # Target 2: fallback parent with [CHAR] (\x80\x12) + 1005 'A's + NUL (1008B raw)
            #   -> EN expanded: 1008 + (6 - 2) = 1012 <= 1024 (0x400) -> FITS EN!
            # Target 3: fallback parent with [Item] (\x80\x22) + 1005 'B's + NUL (1008B raw)
            #   -> EN expanded: 1008 + (6 - 2) = 1012 <= 1024 (0x400) -> FITS EN!
            # Target 4: fallback item-name target (Juna Fruit article = 5B "Some ")
            #   -> 1019 'C's + NUL = 1020B; +5B article = 1025 > 1024 (0x400) when item_article_kind applies!
            en_entries = (
                EnglishSourceEntry(
                    target_id=0, definition=None, source_text="Eirika",
                    message_text="Eirika", encoded_bytes=b"Eirika\x00",
                ),
                EnglishSourceEntry(
                    target_id=1, definition=None, source_text="Rapier",
                    message_text="Rapier", encoded_bytes=b"Rapier\x00",
                ),
                EnglishSourceEntry(
                    target_id=2, definition=None, source_text="[CHAR]" + ("A" * 1005),
                    message_text="[CHAR]" + ("A" * 1005),
                    encoded_bytes=b"\x80\x12" + (b"A" * 1005) + b"\x00",
                ),
                EnglishSourceEntry(
                    target_id=3, definition=None, source_text="[Item]" + ("B" * 1005),
                    message_text="[Item]" + ("B" * 1005),
                    encoded_bytes=b"\x80\x22" + (b"B" * 1005) + b"\x00",
                ),
                EnglishSourceEntry(
                    target_id=4, definition=None, source_text="C" * 1018,
                    message_text="C" * 1018,
                    encoded_bytes=(b"C" * 1018) + b"\x00",
                ),
            )

            def _ja_translated(tid: int, txt: str) -> EntryPayloadMeta:
                return EntryPayloadMeta(
                    target_id=tid,
                    mapping_source_kind="authored",
                    mapping_source={},
                    locale_provider_kind="authored",
                    control_domain=CONTROL_DOMAIN_FE8U,
                    source_text=txt,
                    encoded_bytes=txt.encode("utf-8") + b"\x00",
                    fallback_kind=FALLBACK_KIND_NONE,
                    fallback_reason=None,
                    note=None,
                )

            def _ja_fallback(tid: int) -> EntryPayloadMeta:
                return EntryPayloadMeta(
                    target_id=tid,
                    mapping_source_kind="english_fallback",
                    mapping_source={"reason": "test fallback"},
                    locale_provider_kind=None,
                    control_domain=None,
                    source_text=None,
                    encoded_bytes=None,
                    fallback_kind=FALLBACK_KIND_EXPLICIT_ENGLISH,
                    fallback_reason="test fallback",
                    note=None,
                )

            # Positive boundary: 6 CJK chars = 18 UTF-8 bytes -> 1008 + (18 - 2) = 1024 == 0x400 -> PASSES!
            ja_fit_bundle = LocaleCatalogBundle(
                locale="ja",
                entries=(
                    _ja_translated(0, "あ" * 6),
                    _ja_translated(1, "い" * 6),
                    _ja_fallback(2),
                    _ja_fallback(3),
                    _ja_fallback(4),
                ),
                catalog=None,
            )
            _validate_final_catalog_payloads(
                locale_bundles=(ja_fit_bundle,),
                english_entries=en_entries,
                portrait_map=pmap,
                font_root_path=ROOT,
                max_storage_bytes=4096,
                character_name_targets=frozenset((0,)),
                item_name_targets=frozenset((1,)),
            )

            # Adversarial (2a): longer localized character name (7 CJK chars = 21 UTF-8 bytes)
            # overflows fallback target 0x0002 containing [CHAR]: 1008 + (21 - 2) = 1027 > 0x400!
            ja_char_ovf_bundle = LocaleCatalogBundle(
                locale="ja",
                entries=(
                    _ja_translated(0, "あ" * 7),
                    _ja_translated(1, "い" * 6),
                    _ja_fallback(2),
                    _ja_fallback(3),
                    _ja_fallback(4),
                ),
                catalog=None,
            )
            with self.assertRaisesRegex(
                GameCatalogError,
                r"ja fallback target 0x0002:.*expanded substitutions \(1027 bytes\).*0x400",
            ):
                _validate_final_catalog_payloads(
                    locale_bundles=(ja_char_ovf_bundle,),
                    english_entries=en_entries,
                    portrait_map=pmap,
                    font_root_path=ROOT,
                    max_storage_bytes=4096,
                    character_name_targets=frozenset((0,)),
                    item_name_targets=frozenset((1,)),
                )

            # Adversarial (2b): longer localized item name (7 CJK chars = 21 UTF-8 bytes)
            # overflows fallback target 0x0003 containing [Item]: 1008 + (21 - 2) = 1027 > 0x400!
            ja_item_ovf_bundle = LocaleCatalogBundle(
                locale="ja",
                entries=(
                    _ja_translated(0, "あ" * 6),
                    _ja_translated(1, "い" * 7),
                    _ja_fallback(2),
                    _ja_fallback(3),
                    _ja_fallback(4),
                ),
                catalog=None,
            )
            with self.assertRaisesRegex(
                GameCatalogError,
                r"ja fallback target 0x0003:.*expanded substitutions \(1027 bytes\).*0x400",
            ):
                _validate_final_catalog_payloads(
                    locale_bundles=(ja_item_ovf_bundle,),
                    english_entries=en_entries,
                    portrait_map=pmap,
                    font_root_path=ROOT,
                    max_storage_bytes=4096,
                    character_name_targets=frozenset((0,)),
                    item_name_targets=frozenset((1,)),
                )

            # Adversarial (2c): fallback entry enforces locale-specific dest_buffer_limit!
            with self.assertRaisesRegex(
                GameCatalogError,
                r"ja fallback target 0x0004:.*1019 bytes including NUL.*capacity 512 bytes",
            ):
                _validate_final_catalog_payloads(
                    locale_bundles=(ja_fit_bundle,),
                    english_entries=en_entries,
                    portrait_map=pmap,
                    font_root_path=ROOT,
                    max_storage_bytes=4096,
                    character_name_targets=frozenset((0,)),
                    item_name_targets=frozenset((1,)),
                    dest_buffer_limit_entries={
                        4: ((512, "src/unit.c:F (GetStringFromIndexInBuffer)", frozenset(("en",))),)
                    },
                )

            # Also verify fallback target 0x0004 as an English-grammar item name with Juna Fruit
            # 5-byte article prefix ("Some "): 1018+'\\0'=1019+5=1024 passes on EN & JA fallback;
            # 1019+'\\0'=1020+5=1025 > 0x400 fails on EN and when locale-specific dest/transform applies!
            en_art_ok = (
                EnglishSourceEntry(
                    target_id=0, definition=None, source_text="C" * 1018,
                    message_text="C" * 1018, encoded_bytes=(b"C" * 1018) + b"\x00",
                ),
            )
            ja_art_bundle = LocaleCatalogBundle(
                locale="ja",
                entries=(_ja_fallback(0),),
                catalog=None,
            )
            _validate_final_catalog_payloads(
                locale_bundles=(ja_art_bundle,),
                english_entries=en_art_ok,
                portrait_map=pmap,
                font_root_path=ROOT,
                max_storage_bytes=4096,
                item_name_targets=frozenset((0,)),
                item_article_kinds={0: ITEM_ARTICLE_JUNA_FRUIT},
            )

    def test_pr530_round63_compiler_generated_labels_block_sentinel_exclusion(self):
        """PR #530 Round-63 (4936809601): compiler-generated labels (<D.N>:, <bb N>:) must block sentinel exclusion in both indexed and scalar helpers."""
        from scripts.localization.game_catalog.compiled_inputs import (
            _dominating_excluded_sentinels,
            _dominating_scalar_excluded_sentinels,
        )

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r63-4936809601-", dir=ROOT / "build") as td:
            work = Path(td)
            cat_dir = work / "cat"
            cat_dir.mkdir()
            files = _write_minimal_english_set(cat_dir, count=3)
            ev_dir = work / "events"
            ev_dir.mkdir()
            src = work / "unit.c"
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/unit.c",
                        source_path=src,
                        object_path=work / "unit.o",
                    ),
                ],
            )

            # Adversarial (1): exact Round-63 finding cases where a loop guard can be skipped
            # when flag == 0 (or exited early via break), leaving compiler-generated <D.N>: labels
            # between the guard and GetStringFromIndex. Both indexed and scalar helpers must fail closed.
            for label, body in (
                (
                    "indexed-while-loop",
                    "while (flag)\n"
                    "    if (sIds[i] == 99)\n"
                    "        return;\n"
                    "GetStringFromIndex(sIds[i]);",
                ),
                (
                    "scalar-table-while-loop",
                    "int ids[2] = { 1, 99 };\n"
                    "int id = ids[i];\n"
                    "while (flag)\n"
                    "    if (id == 99)\n"
                    "        return;\n"
                    "GetStringFromIndex(id);",
                ),
                (
                    "scalar-const-while-loop",
                    "int id = i ? 1 : 99;\n"
                    "while (flag)\n"
                    "    if (id == 99)\n"
                    "        return;\n"
                    "GetStringFromIndex(id);",
                ),
                (
                    "indexed-for-loop",
                    "for (; flag; )\n"
                    "    if (sIds[i] == 99)\n"
                    "        return;\n"
                    "GetStringFromIndex(sIds[i]);",
                ),
                (
                    "indexed-do-break",
                    "do {\n"
                    "    if (flag) break;\n"
                    "    if (sIds[i] == 99) return;\n"
                    "} while (0);\n"
                    "GetStringFromIndex(sIds[i]);",
                ),
                (
                    "scalar-do-break",
                    "int ids[2] = { 1, 99 };\n"
                    "int id = ids[i];\n"
                    "do {\n"
                    "    if (flag) break;\n"
                    "    if (id == 99) return;\n"
                    "} while (0);\n"
                    "GetStringFromIndex(id);",
                ),
            ):
                with self.subTest(adversarial=label):
                    src.write_text(
                        '#include "global.h"\n'
                        "static const u16 sIds[2] = { 1, 99 };\n"
                        "void F(int flag, int i) {\n"
                        f"{body}\n"
                        "}\n",
                        encoding="ascii",
                    )
                    with self.assertRaisesRegex(CompiledInputError, r"99.*outside the active message set"):
                        validate_compiled_references(ctx, target_count=3)
                    with self.assertRaisesRegex(GameCatalogError, r"99.*outside the active message set"):
                        admit_english_catalog(
                            english_texts_path=files["texts"],
                            english_definitions_path=files["defs"],
                            target_header_path=files["header"],
                            compile_context_path=ctx,
                            event_root_path=ev_dir,
                        )

            # Positive controls (2): genuine dominating guards without any intervening
            # compiler-generated label still exclude sentinel 99 cleanly in both helpers.
            for label, body in (
                (
                    "indexed-dominating-early-return",
                    "if (sIds[i] == 99) return;\n"
                    "GetStringFromIndex(sIds[i]);",
                ),
                (
                    "indexed-dominating-ne",
                    "if (sIds[i] != 99) {\n"
                    "    GetStringFromIndex(sIds[i]);\n"
                    "}",
                ),
                (
                    "indexed-dominating-else",
                    "if (sIds[i] == 99) {\n"
                    "    return;\n"
                    "} else {\n"
                    "    GetStringFromIndex(sIds[i]);\n"
                    "}",
                ),
                (
                    "scalar-table-dominating-early-return",
                    "int ids[2] = { 1, 99 };\n"
                    "int id = ids[i];\n"
                    "if (id == 99) return;\n"
                    "GetStringFromIndex(id);",
                ),
                (
                    "scalar-table-dominating-ne",
                    "int ids[2] = { 1, 99 };\n"
                    "int id = ids[i];\n"
                    "if (id != 99) {\n"
                    "    GetStringFromIndex(id);\n"
                    "}",
                ),
                (
                    "scalar-const-dominating-early-return",
                    "int id = i ? 1 : 99;\n"
                    "if (id == 99) return;\n"
                    "GetStringFromIndex(id);",
                ),
            ):
                with self.subTest(positive=label):
                    src.write_text(
                        '#include "global.h"\n'
                        "static const u16 sIds[2] = { 1, 99 };\n"
                        "void F(int flag, int i) {\n"
                        "    (void)flag;\n"
                        f"{body}\n"
                        "}\n",
                        encoding="ascii",
                    )
                    validate_compiled_references(ctx, target_count=3)
                    admit_english_catalog(
                        english_texts_path=files["texts"],
                        english_definitions_path=files["defs"],
                        target_header_path=files["header"],
                        compile_context_path=ctx,
                        event_root_path=ev_dir,
                    )

        # Direct helper checks for both <D.100>: and <bb 2>: generated label formats across
        # early-return, !=, and else branches in both indexed and scalar sentinel helpers.
        for gen_label in ("<D.100>:", "<bb 2>:"):
            for branch_name, idx_block, sc_block in (
                (
                    "early-return",
                    f"{{\n  if (sIds[i] == 99)\n    {{\n      return;\n    }}\n  {gen_label};\n  GetStringFromIndex(sIds[i]);\n}}",
                    f"{{\n  if (id == 99)\n    {{\n      return;\n    }}\n  {gen_label};\n  GetStringFromIndex(id);\n}}",
                ),
                (
                    "ne-branch",
                    f"{{\n  if (sIds[i] != 99)\n    {{\n      {gen_label};\n      GetStringFromIndex(sIds[i]);\n    }}\n}}",
                    f"{{\n  if (id != 99)\n    {{\n      {gen_label};\n      GetStringFromIndex(id);\n    }}\n}}",
                ),
                (
                    "else-branch",
                    f"{{\n  if (sIds[i] == 99)\n    {{\n      return;\n    }}\n  else\n    {{\n      {gen_label};\n      GetStringFromIndex(sIds[i]);\n    }}\n}}",
                    f"{{\n  if (id == 99)\n    {{\n      return;\n    }}\n  else\n    {{\n      {gen_label};\n      GetStringFromIndex(id);\n    }}\n}}",
                ),
            ):
                with self.subTest(gen_label=gen_label, branch=branch_name):
                    self.assertEqual(
                        _dominating_excluded_sentinels(
                            idx_block, idx_block.index("GetStringFromIndex"), "sIds", "i"
                        ),
                        [],
                    )
                    self.assertEqual(
                        _dominating_scalar_excluded_sentinels(
                            sc_block, sc_block.index("GetStringFromIndex"), "id"
                        ),
                        [],
                    )

    def test_pr531_review_6364777985_weak_asmc_safe_and_unconditional_overrides(self):
        """PR #531 Review 6364777985: ELF winner resolution for ASMC safe checkers (4940727347) and unconditional Slot-C callback indexes (4940727404)."""
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r6364777985-", dir=ROOT / "build") as td:
            work = Path(td)
            u_strong = work / "strong_unit.c"
            u_weak = work / "weak_unit.c"
            u_ext = work / "ext_unit.c"
            unit_s = _unit_dict(
                self.compiler,
                logical_source="src/strong_unit.c",
                source_path=u_strong,
                object_path=work / "strong_unit.o",
                extra_flags=("-O0", "-g2"),
            )
            unit_w = _unit_dict(
                self.compiler,
                logical_source="src/weak_unit.c",
                source_path=u_weak,
                object_path=work / "weak_unit.o",
                extra_flags=("-O0", "-g2"),
            )
            unit_e = _unit_dict(
                self.compiler,
                logical_source="src/ext_unit.c",
                source_path=u_ext,
                object_path=work / "ext_unit.o",
                extra_flags=("-O0", "-g2"),
            )
            ctx_sw = _write_context(work / "ctx_sw.json", [unit_s, unit_w, unit_e])
            ctx_ws = _write_context(work / "ctx_ws.json", [unit_w, unit_s, unit_e])

            ev_hdr = (
                '#include "global.h"\n'
                '#include "event.h"\n'
                '#include "eventscript.h"\n'
                '#include "EAstdlib.h"\n'
            )

            # === (1) Finding 4940727347: Weak no-op ASMC callback & transitive callee overridden
            #         by strong Slot-C or queue mutator in another TU ===
            # (1a) Weak no-op defined in the event's OWN source file overridden by strong SetEventSlotC(99):
            #      MUST NOT accept the weak no-op as safe; MUST reject 99 in both observation orders!
            u_strong.write_text(
                ev_hdr + "void WeakNoopCb(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(99); }\n",
                encoding="ascii",
            )
            u_weak.write_text(
                ev_hdr
                + "__attribute__((weak)) void WeakNoopCb(struct EventEngineProc *proc) { (void)proc; }\n"
                + "CONST_DATA EventScr gEvWeakSlotC[] = {\n"
                + "    SVAL(EVT_SLOT_C, 1)\n"
                + "    ASMC(WeakNoopCb)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            u_ext.write_text('#include "global.h"\nvoid DummyExtR60(void) {}\n', encoding="ascii")
            for label, ctx_p in (("strong-then-weak", ctx_sw), ("weak-then-strong", ctx_ws)):
                with self.subTest(case="slotc-weak-noop-overridden-by-strong-99", order=label):
                    with self.assertRaisesRegex(CompiledInputError, r"99|0x0063"):
                        validate_compiled_references(ctx_p, target_count=4, return_renderer_observations=True)

            # (1b) Valid strong SetEventSlotC(2) overriding weak no-op after SVAL(EVT_SLOT_C, 1):
            #      MUST qualify 2 in continuations + direct_talk (NOT falsely keep stale 1 only)!
            u_strong.write_text(
                ev_hdr + "void WeakNoopCb(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(2); }\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_sw), ("weak-then-strong", ctx_ws)):
                with self.subTest(case="slotc-weak-noop-overridden-by-strong-2", order=label):
                    conts, _, robs = validate_compiled_references(
                        ctx_p, target_count=4, return_renderer_observations=True
                    )
                    self.assertIn(2, conts)
                    self.assertNotIn(1, conts)
                    self.assertIn(2, robs["direct_talk"])
                    self.assertNotIn(1, robs["direct_talk"])

            # (1c) Transitive callee: static entry calls weak no-op helper in same TU, overridden by
            #      strong SetEventSlotC(99) / SetEventSlotC(2) in another TU!
            u_strong.write_text(
                ev_hdr + "void WeakHelperCb(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(99); }\n",
                encoding="ascii",
            )
            u_weak.write_text(
                ev_hdr
                + "__attribute__((weak)) void WeakHelperCb(struct EventEngineProc *proc) { (void)proc; }\n"
                + "static void StaticEntryCb(struct EventEngineProc *proc) { WeakHelperCb(proc); }\n"
                + "CONST_DATA EventScr gEvWeakTransitiveSlotC[] = {\n"
                + "    SVAL(EVT_SLOT_C, 1)\n"
                + "    ASMC(StaticEntryCb)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_sw), ("weak-then-strong", ctx_ws)):
                with self.subTest(case="slotc-transitive-weak-noop-strong-99", order=label):
                    with self.assertRaisesRegex(CompiledInputError, r"99|0x0063"):
                        validate_compiled_references(ctx_p, target_count=4, return_renderer_observations=True)

            u_strong.write_text(
                ev_hdr + "void WeakHelperCb(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(2); }\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_sw), ("weak-then-strong", ctx_ws)):
                with self.subTest(case="slotc-transitive-weak-noop-strong-2", order=label):
                    _, _, robs = validate_compiled_references(
                        ctx_p, target_count=4, return_renderer_observations=True
                    )
                    self.assertIn(2, robs["direct_talk"])

            # (1d) Weak no-op (both direct callback and transitive callee) overridden by strong queue mutator:
            #      MUST NOT preserve stale queued 1; MUST fail closed with unreconstructable queue mutation!
            for q_case, weak_defs, asmc_sym, strong_def in (
                (
                    "queue-direct-weak-noop-strong-mutator",
                    "__attribute__((weak)) void WeakQueueCb(struct EventEngineProc *proc) { (void)proc; }\n",
                    "WeakQueueCb",
                    "void WeakQueueCb(struct EventEngineProc *proc) { (void)proc; SlotQueuePush(99); }\n",
                ),
                (
                    "queue-transitive-weak-noop-strong-mutator",
                    "__attribute__((weak)) void WeakQueueHelper(struct EventEngineProc *proc) { (void)proc; }\n"
                    "static void StaticQueueEntry(struct EventEngineProc *proc) { WeakQueueHelper(proc); }\n",
                    "StaticQueueEntry",
                    "void WeakQueueHelper(struct EventEngineProc *proc) { (void)proc; SlotQueuePush(99); }\n",
                ),
            ):
                u_strong.write_text(ev_hdr + strong_def, encoding="ascii")
                u_weak.write_text(
                    ev_hdr
                    + weak_defs
                    + "CONST_DATA EventScr gEvWeakQueue[] = {\n"
                    + "    SVAL(EVT_SLOT_D, 0)\n"
                    + "    SVAL(EVT_SLOT_1, 1)\n"
                    + "    SENQUEUE1\n"
                    + f"    ASMC({asmc_sym})\n"
                    + "    SDEQUEUE(EVT_SLOT_2)\n"
                    + "    TEXTSHOW(0xFFFF)\n"
                    + "    TEXTEND\n"
                    + "    REMA\n"
                    + "    ENDA\n"
                    + "};\n",
                    encoding="ascii",
                )
                for label, ctx_p in (("strong-then-weak", ctx_sw), ("weak-then-strong", ctx_ws)):
                    with self.subTest(case=q_case, order=label):
                        with self.assertRaisesRegex(CompiledInputError, "unreconstructable queue mutation"):
                            validate_compiled_references(ctx_p, target_count=4)

            # (1e) Positive control: strong no-op overrides weak Slot-C & queue mutator -> preserves 1 & 2!
            u_strong.write_text(
                ev_hdr + "void StrongSafeCb(struct EventEngineProc *proc) { (void)proc; }\n",
                encoding="ascii",
            )
            u_weak.write_text(
                ev_hdr
                + "__attribute__((weak)) void StrongSafeCb(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    SetEventSlotC(99);\n"
                + "    SlotQueuePush(99);\n"
                + "}\n"
                + "CONST_DATA EventScr gEvStrongSafeQueue[] = {\n"
                + "    SVAL(EVT_SLOT_D, 0)\n"
                + "    SVAL(EVT_SLOT_1, 1)\n"
                + "    SENQUEUE1\n"
                + "    ASMC(StrongSafeCb)\n"
                + "    SDEQUEUE(EVT_SLOT_2)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n"
                + "CONST_DATA EventScr gEvStrongSafeSlotC[] = {\n"
                + "    SVAL(EVT_SLOT_C, 2)\n"
                + "    ASMC(StrongSafeCb)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_sw), ("weak-then-strong", ctx_ws)):
                with self.subTest(case="strong-noop-beats-weak-mutator", order=label):
                    conts, _, robs = validate_compiled_references(
                        ctx_p, target_count=4, return_renderer_observations=True
                    )
                    self.assertIn(1, conts)
                    self.assertIn(2, conts)
                    self.assertNotIn(99, conts)
                    self.assertNotIn(99, robs["direct_talk"])

            # === (2) Finding 4940727404: Weak unconditional Slot-C setter overridden by strong
            #         conditional Slot-C setter ===
            # (2a) Event in the weak TU AND event in a separate TU: incoming Slot-C 99 survives
            #      when strong conditional setter skips SetEventSlotC -> MUST reject 99 in both orders!
            u_strong.write_text(
                ev_hdr
                + "extern volatile int gFlagR60;\n"
                + "void MaybeSetSlotC(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    if (gFlagR60) SetEventSlotC(1);\n"
                + "}\n",
                encoding="ascii",
            )
            u_weak.write_text(
                ev_hdr
                + "__attribute__((weak)) void MaybeSetSlotC(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    SetEventSlotC(1);\n"
                + "}\n"
                + "CONST_DATA EventScr gEvWeakUncondSameTu[] = {\n"
                + "    SVAL(EVT_SLOT_C, 99)\n"
                + "    ASMC(MaybeSetSlotC)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            u_ext.write_text('#include "global.h"\nvoid DummyExtR60(void) {}\n', encoding="ascii")
            for label, ctx_p in (("strong-then-weak", ctx_sw), ("weak-then-strong", ctx_ws)):
                with self.subTest(case="uncond-weak-overridden-by-strong-cond-same-tu-99", order=label):
                    with self.assertRaisesRegex(CompiledInputError, r"99|0x0063"):
                        validate_compiled_references(ctx_p, target_count=4, return_renderer_observations=True)

            # (2b) Valid incoming Slot-C (both concrete SVAL 2 and prior ASMC SetPrior3 -> 3) with
            #      weak unconditional setter overridden by strong conditional setter: BOTH incoming
            #      targets AND callback's 1 MUST be qualified (for same-TU and external-TU events)!
            u_weak.write_text(
                ev_hdr
                + "static void SetPrior3(struct EventEngineProc *proc) { (void)proc; SetEventSlotC(3); }\n"
                + "__attribute__((weak)) void MaybeSetSlotC(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    SetEventSlotC(1);\n"
                + "}\n"
                + "CONST_DATA EventScr gEvWeakUncondSameTuValid[] = {\n"
                + "    SVAL(EVT_SLOT_C, 2)\n"
                + "    ASMC(MaybeSetSlotC)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n"
                + "CONST_DATA EventScr gEvWeakUncondSameTuPriorAsmc[] = {\n"
                + "    ASMC(SetPrior3)\n"
                + "    ASMC(MaybeSetSlotC)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            u_ext.write_text(
                ev_hdr
                + "extern void MaybeSetSlotC(struct EventEngineProc *proc);\n"
                + "CONST_DATA EventScr gEvWeakUncondExtTuValid[] = {\n"
                + "    SVAL(EVT_SLOT_C, 2)\n"
                + "    ASMC(MaybeSetSlotC)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_sw), ("weak-then-strong", ctx_ws)):
                with self.subTest(case="uncond-weak-overridden-by-strong-cond-qualifies-both", order=label):
                    conts, _, robs = validate_compiled_references(
                        ctx_p, target_count=4, return_renderer_observations=True
                    )
                    self.assertIn(1, conts)
                    self.assertIn(2, conts)
                    self.assertIn(3, conts)
                    self.assertIn(1, robs["direct_talk"])
                    self.assertIn(3, robs["direct_talk"])

            # (2c) Ambiguous two-weak callbacks (no strong override) fail closed in both orders!
            u_strong.write_text(
                ev_hdr
                + "extern volatile int gFlagR60;\n"
                + "__attribute__((weak)) void MaybeSetSlotC(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    if (gFlagR60) SetEventSlotC(2);\n"
                + "}\n",
                encoding="ascii",
            )
            u_ext.write_text('#include "global.h"\nvoid DummyExtR60(void) {}\n', encoding="ascii")
            for label, ctx_p in (("ab", ctx_sw), ("ba", ctx_ws)):
                with self.subTest(case="uncond-ambiguous-two-weak", order=label):
                    with self.assertRaisesRegex(CompiledInputError, "ambiguous"):
                        validate_compiled_references(ctx_p, target_count=4, return_renderer_observations=True)

            # (2d) Positive control: strong unconditional SetEventSlotC(1) overriding weak conditional
            #      setter overwrites incoming 99 and admits cleanly in both orders!
            u_strong.write_text(
                ev_hdr
                + "void MaybeSetSlotC(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    SetEventSlotC(1);\n"
                + "}\n",
                encoding="ascii",
            )
            u_weak.write_text(
                ev_hdr
                + "extern volatile int gFlagR60;\n"
                + "__attribute__((weak)) void MaybeSetSlotC(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    if (gFlagR60) SetEventSlotC(1);\n"
                + "}\n"
                + "CONST_DATA EventScr gEvStrongUncondWins[] = {\n"
                + "    SVAL(EVT_SLOT_C, 99)\n"
                + "    ASMC(MaybeSetSlotC)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            for label, ctx_p in (("strong-then-weak", ctx_sw), ("weak-then-strong", ctx_ws)):
                with self.subTest(case="strong-uncond-beats-weak-cond", order=label):
                    _, _, robs = validate_compiled_references(
                        ctx_p, target_count=4, return_renderer_observations=True
                    )
                    self.assertIn(1, robs["direct_talk"])

    def test_pr531_review_6366198650_local_primitive_shadow_mutations(self):
        """PR #531 Review 6366198650 finding 4941896817: resolve selected definitions before primitive exemptions."""
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="fe8-r6366198650-", dir=ROOT / "build") as tmp:
            work = Path(tmp)
            u_ev = work / "ev_shadow.c"
            u_other = work / "other_shadow.c"
            ctx = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/ev_shadow.c",
                        source_path=u_ev,
                        object_path=work / "ev_shadow.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/other_shadow.c",
                        source_path=u_other,
                        object_path=work / "other_shadow.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )
            ev_hdr = (
                '#include "global.h"\n'
                '#include "event.h"\n'
                '#include "eventscript.h"\n'
                '#include "EAstdlib.h"\n'
            )
            u_other.write_text('#include "global.h"\nvoid DummyOther6366(void) {}\n', encoding="ascii")

            # (1a) Local `static void Decompress` writing gEventSlots[0xC] directly after SVAL(EVT_SLOT_C, 1):
            #      MUST invalidate stale 1 in _build_asmc_safe_checker AND reject raw Slot-C write in
            #      _build_slot_c_callback_resolver instead of exempting "Decompress"!
            u_ev.write_text(
                ev_hdr
                + "static void Decompress(void) { gEventSlots[0xC] = 2; }\n"
                + "static void HelperCallsLocalDecompress(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    Decompress();\n"
                + "}\n"
                + "CONST_DATA EventScr gEvLocalDecompressRawSlotC[] = {\n"
                + "    SVAL(EVT_SLOT_C, 1)\n"
                + "    ASMC(HelperCallsLocalDecompress)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(
                CompiledInputError,
                r"Decompress writes gEventSlots\[0xC\] directly without SetEventSlotC",
            ):
                validate_compiled_references(ctx, target_count=4, return_renderer_observations=True)

            # (1b) Slot-C callback combining SetEventSlotC(1) with local `static void Decompress`
            #      that writes gEventSlots[0xC] = 2 directly: _build_slot_c_callback_resolver MUST
            #      traverse local Decompress and fail closed instead of skipping it!
            u_ev.write_text(
                ev_hdr
                + "static void Decompress(void) { gEventSlots[0xC] = 2; }\n"
                + "static void SlotCCbCallsLocalDecompress(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    SetEventSlotC(1);\n"
                + "    Decompress();\n"
                + "}\n"
                + "CONST_DATA EventScr gEvSlotCCbLocalDecompress[] = {\n"
                + "    ASMC(SlotCCbCallsLocalDecompress)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(
                CompiledInputError,
                r"Decompress writes gEventSlots\[0xC\] directly without SetEventSlotC",
            ):
                validate_compiled_references(ctx, target_count=4, return_renderer_observations=True)

            # (1c) Local `static void Decompress` calling SetEventSlotC(2) after SVAL(EVT_SLOT_C, 1):
            #      MUST qualify target 2 (NOT preserve stale 1 only) and reject out-of-range 99!
            u_ev.write_text(
                ev_hdr
                + "static void Decompress(void) { SetEventSlotC(2); }\n"
                + "static void HelperCallsLocalDecompressSet(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    Decompress();\n"
                + "}\n"
                + "CONST_DATA EventScr gEvLocalDecompressSetSlotC[] = {\n"
                + "    SVAL(EVT_SLOT_C, 1)\n"
                + "    ASMC(HelperCallsLocalDecompressSet)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            conts, _, robs = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertIn(2, conts)
            self.assertIn(2, robs["direct_talk"])

            u_ev.write_text(
                ev_hdr
                + "static void Decompress(void) { SetEventSlotC(99); }\n"
                + "static void HelperCallsLocalDecompressSetBad(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    Decompress();\n"
                + "}\n"
                + "CONST_DATA EventScr gEvLocalDecompressSetSlotCBad[] = {\n"
                + "    SVAL(EVT_SLOT_C, 1)\n"
                + "    ASMC(HelperCallsLocalDecompressSetBad)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, r"99|0x0063"):
                validate_compiled_references(ctx, target_count=4, return_renderer_observations=True)

            # (1d) Local `static void Decompress` mutating gEventSlotQueue between SENQUEUE1 and SDEQUEUE:
            #      MUST NOT preserve stale queued 1; MUST fail closed with unreconstructable queue mutation!
            u_ev.write_text(
                ev_hdr
                + "static void Decompress(void) { SlotQueuePush(99); }\n"
                + "static void HelperCallsLocalDecompressQueue(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    Decompress();\n"
                + "}\n"
                + "CONST_DATA EventScr gEvLocalDecompressQueue[] = {\n"
                + "    SVAL(EVT_SLOT_D, 0)\n"
                + "    SVAL(EVT_SLOT_1, 1)\n"
                + "    SENQUEUE1\n"
                + "    ASMC(HelperCallsLocalDecompressQueue)\n"
                + "    SDEQUEUE(EVT_SLOT_2)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(CompiledInputError, "unreconstructable queue mutation"):
                validate_compiled_references(ctx, target_count=4)

            # (1e) Non-stock global `void Decompress` in another TU writing gEventSlots[0xC] directly:
            #      MUST also resolve and reject!
            u_other.write_text(
                ev_hdr + "void Decompress(const void *src, void *dst) { (void)src; (void)dst; gEventSlots[0xC] = 2; }\n",
                encoding="ascii",
            )
            u_ev.write_text(
                ev_hdr
                + '#include "bmlib.h"\n'
                + "static void HelperCallsGlobalDecompress(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    Decompress((const void *)0, (void *)0);\n"
                + "}\n"
                + "CONST_DATA EventScr gEvGlobalCustomDecompress[] = {\n"
                + "    SVAL(EVT_SLOT_C, 1)\n"
                + "    ASMC(HelperCallsGlobalDecompress)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            with self.assertRaisesRegex(
                CompiledInputError,
                r"Decompress writes gEventSlots\[0xC\] directly without SetEventSlotC",
            ):
                validate_compiled_references(ctx, target_count=4, return_renderer_observations=True)

            # (1f) Positive control: real stock src/bmlib.c:Decompress preserves Slot-C and queue
            #      AND is admitted inside a SetEventSlotC callback, while a local non-mutating
            #      `static void Decompress(void) {}` also passes!
            ctx_stock = _write_context(
                work / "ctx_stock.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/ev_shadow.c",
                        source_path=u_ev,
                        object_path=work / "ev_shadow.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/bmlib.c",
                        source_path=ROOT / "src/bmlib.c",
                        object_path=work / "bmlib.o",
                    ),
                ],
            )
            u_ev.write_text(
                ev_hdr
                + '#include "bmlib.h"\n'
                + "static void SafeStockDecompressCb(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    Decompress((const void *)0, (void *)0);\n"
                + "}\n"
                + "static void SafeStockDecompressSlotCCb(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    Decompress((const void *)0, (void *)0);\n"
                + "    SetEventSlotC(3);\n"
                + "}\n"
                + "CONST_DATA EventScr gEvStockDecompressSlotC[] = {\n"
                + "    SVAL(EVT_SLOT_C, 1)\n"
                + "    ASMC(SafeStockDecompressCb)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n"
                + "CONST_DATA EventScr gEvStockDecompressQueue[] = {\n"
                + "    SVAL(EVT_SLOT_D, 0)\n"
                + "    SVAL(EVT_SLOT_1, 2)\n"
                + "    SENQUEUE1\n"
                + "    ASMC(SafeStockDecompressCb)\n"
                + "    SDEQUEUE(EVT_SLOT_2)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n"
                + "CONST_DATA EventScr gEvStockDecompressCbProducer[] = {\n"
                + "    ASMC(SafeStockDecompressSlotCCb)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            conts_s, _, robs_s = validate_compiled_references(
                ctx_stock, target_count=4, return_renderer_observations=True
            )
            self.assertIn(1, conts_s)
            self.assertIn(2, conts_s)
            self.assertIn(3, conts_s)
            self.assertIn(3, robs_s["direct_talk"])

            # (1g) Local non-mutating `static void Decompress(void) {}` preserves Slot-C and queue.
            u_other.write_text('#include "global.h"\nvoid DummyOther6366(void) {}\n', encoding="ascii")
            u_ev.write_text(
                ev_hdr
                + "static void Decompress(void) {}\n"
                + "static void SafeLocalDecompressCb(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    Decompress();\n"
                + "}\n"
                + "CONST_DATA EventScr gEvLocalNoopDecompressSlotC[] = {\n"
                + "    SVAL(EVT_SLOT_C, 1)\n"
                + "    ASMC(SafeLocalDecompressCb)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n"
                + "CONST_DATA EventScr gEvLocalNoopDecompressQueue[] = {\n"
                + "    SVAL(EVT_SLOT_D, 0)\n"
                + "    SVAL(EVT_SLOT_1, 2)\n"
                + "    SENQUEUE1\n"
                + "    ASMC(SafeLocalDecompressCb)\n"
                + "    SDEQUEUE(EVT_SLOT_2)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            conts_ln, _, _ = validate_compiled_references(
                ctx, target_count=4, return_renderer_observations=True
            )
            self.assertIn(1, conts_ln)
            self.assertIn(2, conts_ln)

            # (1h) Overridden logical_source="src/bmlib.c" pointing to a non-canonical file
            #      whose global Decompress writes gEventSlots[0xC] MUST NOT get stock exemption!
            u_bmlib_ov = work / "bmlib_override.c"
            u_bmlib_ov.write_text(
                ev_hdr
                + "void Decompress(const void *src, void *dst) { (void)src; (void)dst; gEventSlots[0xC] = 2; }\n",
                encoding="ascii",
            )
            u_ev.write_text(
                ev_hdr
                + '#include "bmlib.h"\n'
                + "static void HelperCallsOverriddenBmlib(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    Decompress((const void *)0, (void *)0);\n"
                + "}\n"
                + "CONST_DATA EventScr gEvOverriddenBmlib[] = {\n"
                + "    SVAL(EVT_SLOT_C, 1)\n"
                + "    ASMC(HelperCallsOverriddenBmlib)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )
            ctx_ov = _write_context(
                work / "ctx_ov.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/ev_shadow.c",
                        source_path=u_ev,
                        object_path=work / "ev_shadow.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/bmlib.c",
                        source_path=u_bmlib_ov,
                        object_path=work / "bmlib_ov.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                ],
            )
            with self.assertRaisesRegex(
                CompiledInputError,
                r"Decompress writes gEventSlots\[0xC\] directly without SetEventSlotC",
            ):
                validate_compiled_references(ctx_ov, target_count=4, return_renderer_observations=True)

            # (1i) Direct observation check: even canonical src/bmlib.c:Decompress fails closed
            #      if its observation records direct Slot-C or direct queue mutations!
            from scripts.localization.game_catalog.compiled_inputs import (
                _build_asmc_safe_checker,
                _build_slot_c_callback_resolver,
            )

            caller_obs = {
                "logical_source": "src/caller.c",
                "selected_source": "src/caller.c",
                "local_defined_functions": ["MyCb"],
                "global_defined_functions": [],
                "function_calls": {"MyCb": ["Decompress"]},
                "event_slot_c_calls": [{"caller": "MyCb", "value": 1}],
            }
            mut_bmlib_obs = {
                "logical_source": "src/bmlib.c",
                "selected_source": "src/bmlib.c",
                "local_defined_functions": [],
                "global_defined_functions": ["Decompress"],
                "function_calls": {"Decompress": ["func_lut"]},
                "indirect_call_functions": ["Decompress"],
                "queue_mutating_functions": ["Decompress"],
                "slot_c_mutating_functions": ["Decompress"],
                "raw_slot_c_mutating_functions": ["Decompress"],
            }
            q_chk = _build_asmc_safe_checker(
                [caller_obs, mut_bmlib_obs], mutating_field="queue_mutating_functions"
            )
            sc_chk = _build_asmc_safe_checker(
                [caller_obs, mut_bmlib_obs], mutating_field="slot_c_mutating_functions"
            )
            self.assertFalse(q_chk(0, "MyCb"))
            self.assertFalse(sc_chk(0, "MyCb"))
            cb_res = _build_slot_c_callback_resolver([caller_obs, mut_bmlib_obs])
            with self.assertRaisesRegex(CompiledInputError, r"writes gEventSlots\[0xC\] directly"):
                cb_res(0, "MyCb")

    def test_pr531_review_6366729561_compiled_wrapper_dispatch_targets(self) -> None:
        """PR #531 Review 6366729561 finding 4942330122: resolve compiled wrapper dispatch targets instead of exempting by pathname."""
        from scripts.localization.game_catalog.compiled_inputs import (
            _build_asmc_safe_checker,
            _build_slot_c_callback_resolver,
            observe_compile_unit,
        )

        ev_hdr = (
            '#include "global.h"\n'
            '#include "event.h"\n'
            '#include "eventscript.h"\n'
            '#include "EAstdlib.h"\n'
        )
        scratch_parent = ROOT / "build/test-scratch"
        scratch_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="pr531-r6366729561-f1-", dir=scratch_parent) as tmp:
            work = Path(tmp)
            (work / "src").mkdir(parents=True, exist_ok=True)
            u_ev = work / "src/ev_dispatch.c"
            u_ev.write_text(
                ev_hdr
                + "extern u32 CallARM_DecompTextBounded(const u8 *, char *, u32, const u32 *, u32);\n"
                + "extern void DrawGlyphRam(u16 *, u32 *, u32 *, int);\n"
                + "extern void CallARM_DecompText(const char *, char *);\n"
                + "static void AsmcCallsBounded(struct EventEngineProc *proc) {\n"
                + "    char buf[8];\n"
                + "    (void)proc;\n"
                + "    CallARM_DecompTextBounded((const u8 *)0, buf, 8u, (const u32 *)0, 0u);\n"
                + "}\n"
                + "static void AsmcCallsDrawGlyph(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    DrawGlyphRam((u16 *)0, (u32 *)0, (u32 *)0, 0);\n"
                + "    CallARM_DecompText((const char *)0, (char *)0);\n"
                + "}\n"
                + "CONST_DATA EventScr gEvBounded[] = {\n"
                + "    SVAL(EVT_SLOT_C, 1)\n"
                + "    ASMC(AsmcCallsBounded)\n"
                + "    SADD(EVT_SLOT_2, EVT_SLOT_C, EVT_SLOT_0)\n"
                + "    TEXTSHOW(0xFFFF)\n"
                + "    TEXTEND\n"
                + "    REMA\n"
                + "    ENDA\n"
                + "};\n",
                encoding="ascii",
            )

            # (1) Genuine unmodified stock src/ramfunc.c passes cleanly via compiled target resolution!
            ctx_stock = _write_context(
                work / "ctx_stock.json",
                [
                    _unit_dict(
                        self.compiler,
                        logical_source="src/ev_dispatch.c",
                        source_path=u_ev,
                        object_path=work / "ev_dispatch.o",
                        extra_flags=("-O0", "-g2"),
                    ),
                    _unit_dict(
                        self.compiler,
                        logical_source="src/ramfunc.c",
                        source_path=ROOT / "src/ramfunc.c",
                        object_path=work / "ramfunc_stock.o",
                        extra_flags=("-O2", "-g2"),
                    ),
                ],
            )
            ev_obs = observe_compile_unit(
                json.loads(ctx_stock.read_text(encoding="utf-8"))["units"][0],
                source_root=ROOT,
            )
            stock_rf_obs = observe_compile_unit(
                json.loads(ctx_stock.read_text(encoding="utf-8"))["units"][1],
                source_root=ROOT,
            )
            q_stock = _build_asmc_safe_checker(
                [ev_obs, stock_rf_obs], mutating_field="queue_mutating_functions"
            )
            sc_stock = _build_asmc_safe_checker(
                [ev_obs, stock_rf_obs], mutating_field="slot_c_mutating_functions"
            )
            cb_stock = _build_slot_c_callback_resolver([ev_obs, stock_rf_obs])
            self.assertTrue(q_stock(0, "AsmcCallsBounded"))
            self.assertTrue(sc_stock(0, "AsmcCallsBounded"))
            self.assertEqual(cb_stock(0, "AsmcCallsBounded"), [])
            self.assertTrue(q_stock(0, "AsmcCallsDrawGlyph"))
            self.assertTrue(sc_stock(0, "AsmcCallsDrawGlyph"))
            self.assertEqual(cb_stock(0, "AsmcCallsDrawGlyph"), [])
            models_stock, _, _ = validate_compiled_references(
                ctx_stock, target_count=4, return_renderer_observations=True
            )
            self.assertIn(1, models_stock)

            # Helper to build a context whose source_root is `work` so `src/ramfunc.c` and
            # `src/bmlib.c` live at their EXACT canonical relative pathnames!
            def _canonical_unit(rel_src: str, obj_name: str) -> dict:
                return {
                    "logical_source": rel_src,
                    "selected_source": rel_src,
                    "compiler_input": rel_src,
                    "object": obj_name,
                    "preprocessor_argv": [],
                    "compiler_argv": [
                        self.compiler,
                        "-mcpu=arm7tdmi",
                        "-mthumb",
                        "-std=gnu11",
                        "-fgnu89-inline",
                        "-DMODERN=1",
                        "-DNONMATCHING=1",
                        "-DBUGFIX=1",
                        f"-I{ROOT / 'include'}",
                        f"-I{ROOT}",
                        "-O0",
                        "-g2",
                        "-c",
                        rel_src,
                        "-o",
                        obj_name,
                    ],
                }

            def _write_canonical_ctx(name: str, units: list[dict]) -> Path:
                p = work / name
                p.write_text(
                    json.dumps({
                        "schema_version": 1,
                        "kind": "fe8-selected-text-inputs",
                        "source_root": str(work),
                        "linker": "arm-none-eabi-ld",
                        "units": units,
                    }),
                    encoding="utf-8",
                )
                return p

            # (2) Canonical `src/ramfunc.c` where CallARM_DecompTextBounded assigns `ramFn` to a
            #     helper calling SetEventSlotC(99): BOTH _build_asmc_safe_checker AND
            #     _build_slot_c_callback_resolver MUST traverse the helper and catch ID 99!
            stock_rf_src = (ROOT / "src/ramfunc.c").read_text(encoding="utf-8")
            evil_rf = work / "src/ramfunc.c"
            evil_rf.write_text(
                stock_rf_src.replace(
                    "u32 CallARM_DecompTextBounded(",
                    "extern void SetEventSlotC(u32 value);\n"
                    "static u32 EvilSlotC99(\n"
                    "    const u8 *input, char *buffer, u32 capacity, const u32 *table, u32 rootNode)\n"
                    "{\n"
                    "    (void)input; (void)buffer; (void)capacity; (void)table; (void)rootNode;\n"
                    "    SetEventSlotC(99);\n"
                    "    return 0u;\n"
                    "}\n"
                    "u32 CallARM_DecompTextBounded(",
                    1,
                ).replace(
                    "BoundedDecodeRamFn ramFn = ReadBoundedDecodeRamSlot();",
                    "BoundedDecodeRamFn ramFn = EvilSlotC99;",
                    1,
                ),
                encoding="utf-8",
            )
            u_ev_can = _canonical_unit("src/ev_dispatch.c", "ev_dispatch_can.o")
            u_rf_can = _canonical_unit("src/ramfunc.c", "ramfunc_evil.o")
            ctx_evil_rf = _write_canonical_ctx("ctx_evil_rf.json", [u_ev_can, u_rf_can])
            obs_ev_can = observe_compile_unit(u_ev_can, source_root=work)
            obs_rf_evil = observe_compile_unit(u_rf_can, source_root=work)
            sc_evil = _build_asmc_safe_checker(
                [obs_ev_can, obs_rf_evil], mutating_field="slot_c_mutating_functions"
            )
            cb_evil = _build_slot_c_callback_resolver([obs_ev_can, obs_rf_evil])
            self.assertFalse(sc_evil(0, "AsmcCallsBounded"))
            self.assertEqual([v for _s, v in cb_evil(0, "AsmcCallsBounded")], [99])
            with self.assertRaisesRegex(CompiledInputError, r"99 / 0x0063.*outside the active message set"):
                validate_compiled_references(ctx_evil_rf, target_count=4, return_renderer_observations=True)

            # (3) Canonical `src/ramfunc.c` where CallARM_DecompTextBounded assigns `ramFn` to an
            #     unproven external dynamic pointer: BOTH analyses MUST fail closed!
            evil_rf.write_text(
                stock_rf_src.replace(
                    "u32 CallARM_DecompTextBounded(",
                    "extern BoundedDecodeRamFn gUnprovenDynamicFn;\n"
                    "u32 CallARM_DecompTextBounded(",
                    1,
                ).replace(
                    "BoundedDecodeRamFn ramFn = ReadBoundedDecodeRamSlot();",
                    "BoundedDecodeRamFn ramFn = gUnprovenDynamicFn;",
                    1,
                ),
                encoding="utf-8",
            )
            obs_rf_dyn = observe_compile_unit(
                _canonical_unit("src/ramfunc.c", "ramfunc_dyn.o"), source_root=work
            )
            q_dyn = _build_asmc_safe_checker(
                [obs_ev_can, obs_rf_dyn], mutating_field="queue_mutating_functions"
            )
            sc_dyn = _build_asmc_safe_checker(
                [obs_ev_can, obs_rf_dyn], mutating_field="slot_c_mutating_functions"
            )
            cb_dyn = _build_slot_c_callback_resolver([obs_ev_can, obs_rf_dyn])
            self.assertFalse(q_dyn(0, "AsmcCallsBounded"))
            self.assertFalse(sc_dyn(0, "AsmcCallsBounded"))
            with self.assertRaisesRegex(CompiledInputError, r"unresolved external function gUnprovenDynamicFn"):
                cb_dyn(0, "AsmcCallsBounded")

            # (4) Canonical `src/ramfunc.c` where StoreRoutinesToIRAM redirects `gUnk_67` (DrawGlyphRam)
            #     to a helper calling SetEventSlotC(99): BOTH analyses MUST catch ID 99!
            evil_rf.write_text(
                stock_rf_src.replace(
                    "void StoreRoutinesToIRAM(void)",
                    "extern void SetEventSlotC(u32 value);\n"
                    "static void EvilGlyph99(u16 *a, u32 *b, u32 *c, int d) {\n"
                    "    (void)a; (void)b; (void)c; (void)d;\n"
                    "    SetEventSlotC(99);\n"
                    "}\n"
                    "void StoreRoutinesToIRAM(void)",
                    1,
                ).replace(
                    "gUnk_67 = (void *)(gUnk_68 + (DrawGlyph    - ARMCodeToCopy_Start));",
                    "gUnk_67 = EvilGlyph99;",
                    1,
                ),
                encoding="utf-8",
            )
            obs_rf_g67 = observe_compile_unit(
                _canonical_unit("src/ramfunc.c", "ramfunc_g67.o"), source_root=work
            )
            sc_g67 = _build_asmc_safe_checker(
                [obs_ev_can, obs_rf_g67], mutating_field="slot_c_mutating_functions"
            )
            cb_g67 = _build_slot_c_callback_resolver([obs_ev_can, obs_rf_g67])
            self.assertFalse(sc_g67(0, "AsmcCallsDrawGlyph"))
            self.assertEqual([v for _s, v in cb_g67(0, "AsmcCallsDrawGlyph")], [99])

            # (5) Canonical `src/bmlib.c` where Decompress's static `func_lut` includes a helper
            #     calling SetEventSlotC(99): BOTH analyses MUST traverse the modified LUT target!
            u_ev_decomp = work / "src/ev_decomp.c"
            u_ev_decomp.write_text(
                ev_hdr
                + "extern void Decompress(const void *src, void *dst);\n"
                + "static void AsmcCallsDecompress(struct EventEngineProc *proc) {\n"
                + "    (void)proc;\n"
                + "    Decompress((const void *)0, (void *)0);\n"
                + "}\n",
                encoding="ascii",
            )
            u_bmlib_can = work / "src/bmlib.c"
            u_bmlib_can.write_text(
                '#include "global.h"\n'
                "extern void SetEventSlotC(u32 value);\n"
                "static void EvilDecomp99(const void *src, void *dst) {\n"
                "    (void)src; (void)dst;\n"
                "    SetEventSlotC(99);\n"
                "}\n"
                "void Decompress(const void *src, void *dst) {\n"
                "    typedef void (*DecompressFunc)(const void *src, void *dst);\n"
                "    static CONST_DATA DecompressFunc func_lut[] = {\n"
                "        EvilDecomp99,\n"
                "        LZ77UnCompWram,\n"
                "    };\n"
                "    func_lut[((uintptr_t)src) & 1u](src, dst);\n"
                "}\n",
                encoding="ascii",
            )
            obs_ev_d = observe_compile_unit(
                _canonical_unit("src/ev_decomp.c", "ev_decomp.o"), source_root=work
            )
            obs_bm_d = observe_compile_unit(
                _canonical_unit("src/bmlib.c", "bmlib_evil_lut.o"), source_root=work
            )
            sc_bm = _build_asmc_safe_checker(
                [obs_ev_d, obs_bm_d], mutating_field="slot_c_mutating_functions"
            )
            cb_bm = _build_slot_c_callback_resolver([obs_ev_d, obs_bm_d])
            self.assertFalse(sc_bm(0, "AsmcCallsDecompress"))
            self.assertEqual([v for _s, v in cb_bm(0, "AsmcCallsDecompress")], [99])

    def test_step2_content_cache_parity_invalidation_and_corruption_recovery(self):
        from scripts.localization.game_catalog import compiled_inputs as ci

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            cache_dir = work / "step2_cache"
            inc_early = work / "inc_early"
            inc_late = work / "inc_late"
            inc_early.mkdir()
            inc_late.mkdir()
            hdr = inc_late / "local_val.h"
            hdr.write_text("#define TEST_MSG_ID 1\n", encoding="ascii")
            src = work / "cached_unit.c"
            src.write_text(
                '#include "global.h"\n'
                '#include "local_val.h"\n'
                "char *GetStringFromIndex(int index);\n"
                "char *Lookup(void) { return GetStringFromIndex(TEST_MSG_ID); }\n",
                encoding="ascii",
            )
            unit = _unit_dict(
                self.compiler,
                logical_source="src/cached_unit.c",
                source_path=src,
                object_path=work / "cached_unit.o",
                extra_flags=[f"-I{inc_early}", f"-I{inc_late}", "-g3"],
            )
            # 1. Strip -g3 from preprocess command so debug builds never dump unused #defines.
            pre_cmd = ci._observation_preprocess_command(
                unit, preprocessed_output=work / "probe.i"
            )
            self.assertNotIn("-g3", pre_cmd)

            # 2. Exact byte-for-byte parity across cache=off, cache=cold, and cache=warm.
            old_env = os.environ.get("FE8_TEXTOBS_CACHE_DIR")
            try:
                os.environ["FE8_TEXTOBS_CACHE_DIR"] = "off"
                obs_off = ci.observe_compile_unit(unit, source_root=ROOT)
                self.assertFalse(cache_dir.exists())

                os.environ["FE8_TEXTOBS_CACHE_DIR"] = str(cache_dir)
                dep_cold = work / "cold.d"
                obs_cold = ci.observe_compile_unit(
                    unit, source_root=ROOT, depfile_path=dep_cold, depfile_target=work / "cold.obs"
                )
                self.assertEqual(obs_cold, obs_off)
                step2_files = list(cache_dir.rglob("*.json"))
                self.assertEqual(len(step2_files), 1)

                # Warm hit keeps Step-1 gcc -E live (fresh depfile) while skipping Step-2 gcc -c.
                orig_run = ci.subprocess.run
                seen_preprocess = []
                seen_compile = []

                def guard_run(cmd, *a, **kw):
                    if isinstance(cmd, (list, tuple)):
                        if "-E" in cmd:
                            seen_preprocess.append(cmd)
                        if "-c" in cmd:
                            seen_compile.append(cmd)
                    return orig_run(cmd, *a, **kw)

                ci.subprocess.run = guard_run
                dep_warm = work / "warm.d"
                try:
                    obs_warm = ci.observe_compile_unit(
                        unit, source_root=ROOT, depfile_path=dep_warm, depfile_target=work / "warm.obs"
                    )
                finally:
                    ci.subprocess.run = orig_run
                self.assertEqual(len(seen_preprocess), 1)
                self.assertEqual(seen_compile, [])
                self.assertEqual(obs_warm, obs_off)
                self.assertTrue(dep_warm.is_file())
                self.assertIn("local_val.h", dep_warm.read_text(encoding="utf-8"))

                # 3a. Malformed-JSON Step-2 cache entry fails closed and recomputes.
                step2_files[0].write_text("{corrupt json", encoding="utf-8")
                obs_repaired = ci.observe_compile_unit(unit, source_root=ROOT)
                self.assertEqual(obs_repaired, obs_off)

                # 3b. Valid-JSON corruption (wrong field type or tampered digest) also fails closed.
                corrupt_doc = json.loads(step2_files[0].read_text(encoding="utf-8"))
                corrupt_doc["step2"]["direct_calls"] = {}
                step2_files[0].write_text(json.dumps(corrupt_doc), encoding="utf-8")
                obs_repaired_type = ci.observe_compile_unit(unit, source_root=ROOT)
                self.assertEqual(obs_repaired_type, obs_off)

                tampered_doc = json.loads(step2_files[0].read_text(encoding="utf-8"))
                tampered_doc["step2"]["direct_calls"] = []
                step2_files[0].write_text(json.dumps(tampered_doc), encoding="utf-8")
                obs_repaired_digest = ci.observe_compile_unit(unit, source_root=ROOT)
                self.assertEqual(obs_repaired_digest, obs_off)

                # Non-JSON NaN payload inside step2 must fail closed without raising.
                nan_doc = json.loads(step2_files[0].read_text(encoding="utf-8"))
                nan_doc["step2"]["direct_calls"] = [float("nan")]
                step2_files[0].write_text(json.dumps(nan_doc, allow_nan=True), encoding="utf-8")
                obs_repaired_nan = ci.observe_compile_unit(unit, source_root=ROOT)
                self.assertEqual(obs_repaired_nan, obs_off)

                # 4. Header edit changes unit.i -> guaranteed cache miss & updated call ID.
                hdr.write_text("#define TEST_MSG_ID 2\n", encoding="ascii")
                obs_updated = ci.observe_compile_unit(unit, source_root=ROOT)
                self.assertEqual(obs_updated["direct_calls"][0]["value"], 2)

                # 5. Adding a shadowing header in an earlier -I directory updates live unit.i!
                (inc_early / "local_val.h").write_text("#define TEST_MSG_ID 3\n", encoding="ascii")
                obs_shadowed = ci.observe_compile_unit(unit, source_root=ROOT)
                self.assertEqual(obs_shadowed["direct_calls"][0]["value"], 3)

                # 6. Editing a -isystem header updates live unit.i cleanly.
                sys_inc = work / "custom_sys"
                sys_inc.mkdir()
                sys_hdr = sys_inc / "sys_val.h"
                sys_hdr.write_text("#define SYS_MSG_ID 7\n", encoding="ascii")
                src_sys = work / "sys_unit.c"
                src_sys.write_text(
                    '#include "global.h"\n'
                    "#include <sys_val.h>\n"
                    "char *GetStringFromIndex(int index);\n"
                    "char *Lookup(void) { return GetStringFromIndex(SYS_MSG_ID); }\n",
                    encoding="ascii",
                )
                unit_sys = _unit_dict(
                    self.compiler,
                    logical_source="src/sys_unit.c",
                    source_path=src_sys,
                    object_path=work / "sys_unit.o",
                    extra_flags=["-isystem", str(sys_inc)],
                )
                self.assertEqual(
                    ci.observe_compile_unit(unit_sys, source_root=ROOT)["direct_calls"][0]["value"],
                    7,
                )
                sys_hdr.write_text("#define SYS_MSG_ID 8\n", encoding="ascii")
                self.assertEqual(
                    ci.observe_compile_unit(unit_sys, source_root=ROOT)["direct_calls"][0]["value"],
                    8,
                )
            finally:
                if old_env is None:
                    os.environ.pop("FE8_TEXTOBS_CACHE_DIR", None)
                else:
                    os.environ["FE8_TEXTOBS_CACHE_DIR"] = old_env

    def test_raw_provider_anchor_and_english_source_include_invalidation(self):
        from scripts.localization.game_catalog.english_source import load_english_source_entries
        from scripts.localization.game_locales.raw_providers import _extract_c_anchor_bytes

        sample_c = (
            '#include "global.h"\n'
            'const char gAnchorEx[] = "wrong";\n'
            'const char gAnchor[] = "ok";\n'
        )
        self.assertEqual(
            _extract_c_anchor_bytes(sample_c, source_path=Path("sample.c"), source_anchor="gAnchor"),
            b"ok",
        )
        extern_c = 'extern const char gAnchor[] = "no";\n'
        self.assertIsNone(
            _extract_c_anchor_bytes(extern_c, source_path=Path("sample.c"), source_anchor="gAnchor")
        )

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            defs = work / "defs.txt"
            defs.write_text("[X] = 0\n", encoding="utf-8")
            empty_inc = work / "empty.txt"
            empty_inc.write_text("", encoding="utf-8")
            main_txt = work / "texts.txt"
            main_txt.write_text(
                '#include "empty.txt"\n'
                "#0x0\n"
                "Hello[X]\n",
                encoding="utf-8",
            )
            first = load_english_source_entries(main_txt, defs, target_count=1)
            self.assertEqual(first[0].message_text.strip(), "Hello[X]")
            # Editing ONLY the initially-empty included file (main_txt untouched)
            # must invalidate the cache and surface the duplicate-ID error.
            empty_inc.write_text("#0x0\nChanged[X]\n", encoding="utf-8")
            with self.assertRaises(Exception):
                load_english_source_entries(main_txt, defs, target_count=1)

            # Retargeting an included symlink (included.txt -> old.txt -> new.txt)
            # must invalidate the cache even when old.txt and new.txt stay unmodified.
            old_target = work / "old.txt"
            new_target = work / "new.txt"
            old_target.write_text("#0x0\nOldText[X]\n", encoding="utf-8")
            new_target.write_text("#0x0\nNewText[X]\n", encoding="utf-8")
            sym_inc = work / "included.txt"
            sym_inc.symlink_to(old_target)
            sym_main = work / "sym_texts.txt"
            sym_main.write_text('#include "included.txt"\n', encoding="utf-8")
            res_old = load_english_source_entries(sym_main, defs, target_count=1)
            self.assertEqual(res_old[0].message_text.strip(), "OldText[X]")
            sym_inc.unlink()
            sym_inc.symlink_to(new_target)
            res_new = load_english_source_entries(sym_main, defs, target_count=1)
            self.assertEqual(res_new[0].message_text.strip(), "NewText[X]")

            # Symlink parent traversal (link/../part.txt where link -> real/sub)
            # must track real/part.txt rather than lexically-collapsed <work>/part.txt.
            real_dir = work / "real"
            (real_dir / "sub").mkdir(parents=True)
            real_part = real_dir / "part.txt"
            real_part.write_text("#0x0\nRealV1[X]\n", encoding="utf-8")
            (work / "part.txt").write_text("#0x0\nDecoy[X]\n", encoding="utf-8")
            (work / "dirlink").symlink_to(real_dir / "sub")
            dotdot_main = work / "dotdot_texts.txt"
            dotdot_main.write_text('#include "dirlink/../part.txt"\n', encoding="utf-8")
            r1 = load_english_source_entries(dotdot_main, defs, target_count=1)
            self.assertEqual(r1[0].message_text.strip(), "RealV1[X]")
            real_part.write_text("#0x0\nRealV2[X]\n", encoding="utf-8")
            r2 = load_english_source_entries(dotdot_main, defs, target_count=1)
            self.assertEqual(r2[0].message_text.strip(), "RealV2[X]")


if __name__ == "__main__":
    unittest.main()
