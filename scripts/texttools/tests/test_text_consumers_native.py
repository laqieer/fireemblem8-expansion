"""Host-native tests for UTF-8 dialogue, CG text, and help-box consumers."""

from __future__ import annotations

import shutil
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TEST_DIR = Path(__file__).resolve().parent
BUILD_DIR = TEST_DIR / ".text_consumer_host_build"
DATA_SOURCE = ROOT / "src" / "data" / "localized_font_data.c"


class TextConsumerNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("cc") is None:
            raise unittest.SkipTest("no host C compiler available")

    def setUp(self):
        shutil.rmtree(BUILD_DIR, ignore_errors=True)
        BUILD_DIR.mkdir()

    def tearDown(self):
        shutil.rmtree(BUILD_DIR, ignore_errors=True)

    def _run(self, command):
        result = subprocess.run(
            [str(value) for value in command],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        return result

    def test_dialogue_cg_and_help_consumers(self):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-no-pie",
            "-funsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u",
            "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
            "-I",
            ROOT / "include",
        ]
        objects = []
        for source in ("scene.c", "cgtext.c", "helpbox.c"):
            output = BUILD_DIR / f"{Path(source).stem}.o"
            self._run(
                common
                + [
                    "-c",
                    ROOT / "src" / source,
                    "-o",
                    output,
                ]
            )
            objects.append(output)

        binary = BUILD_DIR / "text_consumer_host_test"
        self._run(
            common
            + [
                ROOT / "src" / "text_utf8.c",
                TEST_DIR / "text_consumer_host_test.c",
            ]
            + objects
            + [
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(result.stdout.strip(), "text_consumer_host_test: ok")

        # Also verify modern English-only (raw-byte GetStrTalkLen, without FE8_TEXT_UTF8_ENABLED)
        # and archival non-MODERN control for choice sizing in src/scene.c.
        for mode_name, extra_defs, expect_wide in (
            ("modern_en_only", ["-DMODERN=1", "-DNONMATCHING=1", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x01u"], 178),
            ("archival_en_only", ["-DNONMATCHING=1", "-DFE8_ARCHIVAL_BUILD=1"], 0x80),
        ):
            en_common = [
                "cc",
                "-std=gnu89",
                "-Wall",
                "-Wextra",
                "-Werror=implicit-function-declaration",
                "-Werror=declaration-after-statement",
                "-Wno-int-to-pointer-cast",
                "-Wno-pointer-to-int-cast",
                "-Wno-address-of-packed-member",
                "-Wno-unused-parameter",
                "-no-pie",
                "-funsigned-char",
                "-ffunction-sections",
                "-fdata-sections",
                *extra_defs,
                "-I",
                ROOT / "include",
            ]
            scene_obj = BUILD_DIR / f"scene.{mode_name}.o"
            self._run(en_common + ["-c", ROOT / "src" / "scene.c", "-o", scene_obj])
            en_driver = BUILD_DIR / f"talk_choice_en_{mode_name}.c"
            en_driver.write_text(
                '#include "global.h"\n'
                "#include <stdio.h>\n"
                "#include <string.h>\n"
                '#include "scene.h"\n'
                "extern struct TalkState *sTalkState;\n"
                "static int sWide = 0;\n"
                "const char *GetCharTextLen(const char *s, u32 *w) { *w = 8; return s + 1; }\n"
                "int GetStringTextLen(const char *s) { return (int)strlen(s) * 8; }\n"
                "#ifdef MODERN\n"
                "char *GetStringFromIndexInBufferWithLimit(int idx, char *buf, u32 cap) {\n"
                "    const char *t = \"\";\n"
                "    if (sWide) {\n"
                "        if (idx == 0x0843 || idx == 0x0845) t = \"Confirm!\";\n"
                "        else if (idx == 0x0844 || idx == 0x0846) t = \"CancelNow!\";\n"
                "    } else {\n"
                "        if (idx == 0x0843) t = \"Yes\";\n"
                "        else if (idx == 0x0844) t = \"No\";\n"
                "        else if (idx == 0x0845) t = \"Buy\";\n"
                "        else if (idx == 0x0846) t = \"Sell\";\n"
                "    }\n"
                "    snprintf(buf, cap, \"%s\", t);\n"
                "    return buf;\n"
                "}\n"
                "#endif\n"
                "void NumberToStringAscii(int n, char *b) { sprintf(b, \"%d\", n); }\n"
                "char *GetTacticianName(void) { return \"Tact\"; }\n"
                "int main(void) {\n"
                "    static const char sYes[] = { 0x18, 0x00 };\n"
                "    static const char sNo[] = { 0x19, 0x00 };\n"
                "    static const char sBuySell[] = { 0x1A, 0x00 };\n"
                "    static const char sShopCont[] = { 0x1B, 0x00 };\n"
                "    sTalkState->speakingFaceSlot = 0xFF;\n"
                "    sTalkState->activeFaceSlot = 0xFF;\n"
                "    sWide = 0;\n"
                "    if (GetStrTalkLen(sYes, 0) != 0x80 || GetStrTalkLen(sBuySell, 0) != 0x80) return 1;\n"
                "    sWide = 1;\n"
                f"    if (GetStrTalkLen(sYes, 0) != {expect_wide}) return 2;\n"
                f"    if (GetStrTalkLen(sNo, 0) != {expect_wide}) return 3;\n"
                f"    if (GetStrTalkLen(sBuySell, 0) != {expect_wide}) return 4;\n"
                f"    if (GetStrTalkLen(sShopCont, 0) != {expect_wide}) return 5;\n"
                '    puts("talk_choice_en: ok");\n'
                "    return 0;\n"
                "}\n",
                encoding="ascii",
            )
            en_bin = BUILD_DIR / f"talk_choice_en_{mode_name}"
            self._run(
                en_common
                + [en_driver, scene_obj, "-Wl,--gc-sections", "-Wl,--unresolved-symbols=ignore-all", "-o", en_bin]
            )
            en_res = self._run([en_bin])
            self.assertEqual(en_res.stdout.strip(), "talk_choice_en: ok")

    def test_reviewed_consumer_functions(self):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-unused-parameter",
            "-no-pie",
            "-fsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u",
            "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
            "-I",
            ROOT / "include",
        ]
        objects = []
        for source in (
            "bmio.c",
            "opinfo.c",
            "classchg-sel.c",
            "bmsave-multiarena.c",
            "sio_tactician.c",
            "localized_font.c",
        ):
            output = BUILD_DIR / f"{Path(source).stem}.reviewed.o"
            self._run(
                common
                + [
                    "-c",
                    ROOT / "src" / source,
                    "-o",
                    output,
                ]
            )
            objects.append(output)

        preproc = ROOT / "tools" / "preproc" / "preproc"
        if not preproc.is_file():
            self._run(["make", "-C", ROOT / "tools" / "preproc"])
        preprocessed_data = BUILD_DIR / "localized_font_data.pre.c"
        result = self._run([preproc, DATA_SOURCE])
        preprocessed_data.write_text(result.stdout, encoding="utf-8")
        font_data_object = BUILD_DIR / "localized_font_host_data.o"
        self._run(common + ["-c", preprocessed_data, "-o", font_data_object])
        objects.append(font_data_object)

        binary = BUILD_DIR / "text_reviewed_consumers_host_test"
        self._run(
            common
            + [
                ROOT / "src" / "text_utf8.c",
                TEST_DIR / "text_reviewed_consumers_host_test.c",
            ]
            + objects
            + [
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(
            result.stdout.strip(), "text_reviewed_consumers_host_test: ok"
        )

    def test_item_popup_articles_follow_displayed_language(self):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-unused-parameter",
            "-no-pie",
            "-fsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u",
            "-I",
            ROOT / "include",
        ]
        bmitem_object = BUILD_DIR / "bmitem.popup.o"
        self._run(
            common
            + [
                "-c",
                ROOT / "src" / "bmitem.c",
                "-o",
                bmitem_object,
            ]
        )

        binary = BUILD_DIR / "item_popup_article_host_test"
        self._run(
            common
            + [
                TEST_DIR / "item_popup_article_host_test.c",
                bmitem_object,
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(
            result.stdout.strip(), "item_popup_article_host_test: ok"
        )

    def test_popup_prefixes_compose_before_actual_item_names(self):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-unused-parameter",
            "-no-pie",
            "-fsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u",
            "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
            "-I",
            ROOT / "include",
        ]
        objects = []
        for source in ("popup.c", "popup2.c"):
            output = BUILD_DIR / f"{Path(source).stem}.composition.o"
            self._run(
                common
                + [
                    "-c",
                    ROOT / "src" / source,
                    "-o",
                    output,
                ]
            )
            objects.append(output)

        binary = BUILD_DIR / "popup_composition_host_test"
        self._run(
            common
            + [
                TEST_DIR / "popup_composition_host_test.c",
            ]
            + objects
            + [
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(
            result.stdout.strip(), "popup_composition_host_test: ok"
        )

    def test_sio_empty_team_name_uses_actual_bounded_field(self):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-unused-parameter",
            "-no-pie",
            "-fsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u",
            "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
            "-I",
            ROOT / "include",
        ]
        teamlist_object = BUILD_DIR / "sio_teamlist.bounded.o"
        self._run(
            common
            + [
                "-c",
                ROOT / "src" / "sio_teamlist.c",
                "-o",
                teamlist_object,
            ]
        )

        binary = BUILD_DIR / "sio_teamlist_host_test"
        self._run(
            common
            + [
                TEST_DIR / "sio_teamlist_host_test.c",
                teamlist_object,
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(
            result.stdout.strip(), "sio_teamlist_host_test: ok"
        )

    def _run_classreel_host_test(self, mode_name: str, locale_mask: str):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-unused-parameter",
            "-no-pie",
            "-fsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            f"-DFE8_EXPANSION_ENABLED_LOCALE_MASK={locale_mask}",
            "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
            "-I",
            ROOT / "include",
        ]
        opinfo_object = BUILD_DIR / f"opinfo.{mode_name}.o"
        self._run(
            common
            + [
                "-c",
                ROOT / "src" / "opinfo.c",
                "-o",
                opinfo_object,
            ]
        )

        sources = [TEST_DIR / "classreel_cjk_host_test.c"]
        if locale_mask != "0x01u":
            sources.append(ROOT / "src" / "text_utf8.c")

        binary = BUILD_DIR / f"classreel_cjk_host_test_{mode_name}"
        self._run(
            common
            + sources
            + [
                opinfo_object,
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(
            result.stdout.strip(), "classreel_cjk_host_test: ok"
        )

    def test_cjk_class_reel_avoids_letter_sprites_and_vram_flicker(self):
        self._run_classreel_host_test("cjk", "0x07u")
        self._run_classreel_host_test("en_only", "0x01u")

    def _run_classchg_host_test(self, mode_name: str, locale_mask: str):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-unused-parameter",
            "-no-pie",
            "-fsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            f"-DFE8_EXPANSION_ENABLED_LOCALE_MASK={locale_mask}",
            "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
            "-I",
            ROOT / "include",
        ]
        classchg_object = BUILD_DIR / f"classchg_sel.{mode_name}.o"
        self._run(
            common
            + [
                "-c",
                ROOT / "src" / "classchg-sel.c",
                "-o",
                classchg_object,
            ]
        )

        sources = [TEST_DIR / "classchg_cjk_host_test.c"]
        if locale_mask != "0x01u":
            sources.append(ROOT / "src" / "text_utf8.c")

        binary = BUILD_DIR / f"classchg_cjk_host_test_{mode_name}"
        self._run(
            common
            + sources
            + [
                classchg_object,
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(
            result.stdout.strip(), "classchg_cjk_host_test: ok"
        )

    def test_cjk_class_change_avoids_ui_vram_clobber_and_flicker(self):
        self._run_classchg_host_test("cjk", "0x07u")
        self._run_classchg_host_test("en_only", "0x01u")

    def _run_support_remaining_host_test(self, mode_name: str, locale_mask: str):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-unused-parameter",
            "-no-pie",
            "-fsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            f"-DFE8_EXPANSION_ENABLED_LOCALE_MASK={locale_mask}",
            "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
            "-I",
            ROOT / "include",
        ]
        objects = []
        for source in ("uisupport.c", "bonusclaim_helpbox.c"):
            output = BUILD_DIR / f"{Path(source).stem}.{mode_name}.o"
            self._run(
                common
                + [
                    "-c",
                    ROOT / "src" / source,
                    "-o",
                    output,
                ]
            )
            objects.append(output)

        binary = BUILD_DIR / f"support_remaining_host_test_{mode_name}"
        self._run(
            common
            + [
                TEST_DIR / "support_remaining_host_test.c",
            ]
            + objects
            + [
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(
            result.stdout.strip(), "support_remaining_host_test: ok"
        )

    def test_support_remaining_count_ordering_per_active_locale(self):
        self._run_support_remaining_host_test("cjk_multi", "0x07u")
        self._run_support_remaining_host_test("en_only", "0x01u")

    def _run_goal_display_clamp_host_test(self, mode_name: str, modern: bool):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-unused-parameter",
            "-no-pie",
            "-fsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DNONMATCHING=1",
            "-I",
            ROOT / "include",
        ]
        if modern:
            common.append("-DMODERN=1")

        player_iface_obj = BUILD_DIR / f"player_interface.{mode_name}.o"
        self._run(
            common
            + [
                "-c",
                ROOT / "src" / "player_interface.c",
                "-o",
                player_iface_obj,
            ]
        )

        binary = BUILD_DIR / f"goal_display_clamp_host_test_{mode_name}"
        self._run(
            common
            + [
                TEST_DIR / "goal_display_clamp_host_test.c",
                player_iface_obj,
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(
            result.stdout.strip(), "goal_display_clamp_host_test: ok"
        )

    def test_goal_display_clamps_negative_centered_x(self):
        self._run_goal_display_clamp_host_test("modern", modern=True)
        self._run_goal_display_clamp_host_test("archival", modern=False)

    def _run_banim_talk_face_host_test(
        self, mode_name: str, archival: bool, locale_mask: str = "0x07u"
    ):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-unused-parameter",
            "-no-pie",
            "-funsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            f"-DFE8_EXPANSION_ENABLED_LOCALE_MASK={locale_mask}",
            "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
            "-I",
            ROOT / "include",
        ]
        if archival:
            common.append("-DFE8_ARCHIVAL_BUILD=1")
        else:
            common.append("-DFE8_EXPANSION_LOCALIZED_TEXT_AUTO_WRAP=1")

        objects = []
        for source in ("face.c", "scene.c", "text_utf8.c"):
            output = BUILD_DIR / f"{Path(source).stem}.banim_face.{mode_name}.o"
            self._run(
                common
                + [
                    "-c",
                    ROOT / "src" / source,
                    "-o",
                    output,
                ]
            )
            objects.append(output)

        binary = BUILD_DIR / f"banim_talk_face_host_test_{mode_name}"
        self._run(
            common
            + [
                TEST_DIR / "banim_talk_face_host_test.c",
            ]
            + objects
            + [
                "-Wl,--gc-sections",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(
            result.stdout.strip(), "banim_talk_face_host_test: ok"
        )

    def test_banim_talk_single_face_eviction_and_reload(self):
        self._run_banim_talk_face_host_test("modern", archival=False, locale_mask="0x07u")
        self._run_banim_talk_face_host_test("modern_en", archival=False, locale_mask="0x01u")
        self._run_banim_talk_face_host_test("archival", archival=True, locale_mask="0x07u")

    def test_choice_label_buffer_capacity_with_real_decoder(self):
        from scripts.localization.game_catalog.c_emitter import render_declarations
        from scripts.texttools.multilang_codec import build_catalog

        target_count = 0x084C
        messages = [b"\x00"] * target_count
        messages[0x0843] = (b"i" * 64) + b"\x00"   # 65 bytes (overflows 64B buffer)
        messages[0x0844] = (b"i" * 80) + b"\x00"   # 81 bytes
        messages[0x0845] = (b"i" * 64) + b"\x00"   # 65 bytes
        messages[0x0846] = (b"i" * 80) + b"\x00"   # 81 bytes
        messages[0x0847] = (b"i" * 255) + b"\x00"  # 256 bytes (exact 0x100 boundary)
        messages[0x0848] = b"ok\x00"
        messages[0x084B] = b"ACTIVE_PROMPT_PAYLOAD\x01\x19\x00"

        en_catalog = build_catalog(tuple(messages), bit_framed=True)
        ja_catalog = build_catalog(tuple(messages), bit_framed=True)
        max_decoded = max(len(m) for m in messages)

        def _c_bytes(data: bytes) -> str:
            return ", ".join(f"0x{b:02X}" for b in data)

        (BUILD_DIR / "localized_game_text_data.h").write_text(
            "#ifndef GUARD_LOCALIZED_GAME_TEXT_DATA_H\n"
            "#define GUARD_LOCALIZED_GAME_TEXT_DATA_H\n\n"
            "#define FE8_GAME_LOCALIZATION_DATA_PRESENT 1\n"
            f"#define FE8_GAME_LOCALIZATION_TARGET_COUNT {target_count}u\n"
            f"#define FE8_GAME_LOCALIZATION_MAX_DECODED_BYTES {max_decoded}u\n\n"
            "#endif\n",
            encoding="ascii",
        )
        (BUILD_DIR / "game_localization_catalog.h").write_text(
            '#include "game_localization_declarations.h"\n'
            '#include "localized_game_text_data.h"\n',
            encoding="ascii",
        )
        (BUILD_DIR / "game_localization_declarations.h").write_text(
            render_declarations(target_count, ("ja",)), encoding="ascii"
        )

        en_entries = "\n".join(
            f"    {{ gEnBlob + {e.pointer_offset}u, {e.compressed_size}u, "
            f"{e.bit_length}u, {e.decoded_size}u, 1u, 0u, 0u, 0u }},"
            for e in en_catalog.entries
        )
        ja_entries = "\n".join(
            f"    {{ gJaBlob + {e.pointer_offset}u, {e.compressed_size}u, "
            f"{e.bit_length}u, {e.decoded_size}u, 1u, 1u, 0u, 0u }},"
            for e in ja_catalog.entries
        )
        fixture_c = BUILD_DIR / "choice_decoder_fixture.c"
        fixture_c.write_text(
            '#include "global.h"\n'
            '#include "localized_game_text.h"\n'
            '#include "localized_game_text_storage.h"\n'
            '#include "game_localization_catalog.h"\n\n'
            "EWRAM_DATA struct MsgBuffer sMsgString = {0};\n"
            "const u32 gLocalizedGameTextStorageCapacity = sizeof(sMsgString);\n"
            "const u32 gGameLocalizationJaDisplayAliasCount = 0u;\n"
            "const u32 gGameLocalizationZhHansDisplayAliasCount = 0u;\n"
            f"static const u32 gEnNodes[] = {{{', '.join(f'0x{n:08X}u' for n in en_catalog.nodes)}}};\n"
            f"static const u8 gEnBlob[] = {{{_c_bytes(en_catalog.compressed_blob)}}};\n"
            "static const struct GameLocalizationCatalogEntry gEnEntries[] = {\n"
            f"{en_entries}\n"
            "};\n"
            "const struct GameLocalizationLocaleCatalog gGameLocalizationEnglishCatalog = {\n"
            f"    gEnNodes, {len(en_catalog.nodes)}u, {en_catalog.root_index}u,\n"
            f"    gEnBlob, {len(en_catalog.compressed_blob)}u,\n"
            f"    gEnEntries, {target_count}u, {max_decoded}u, {target_count}u, 0u, 0u\n"
            "};\n"
            f"static const u32 gJaNodes[] = {{{', '.join(f'0x{n:08X}u' for n in ja_catalog.nodes)}}};\n"
            f"static const u8 gJaBlob[] = {{{_c_bytes(ja_catalog.compressed_blob)}}};\n"
            "static const struct GameLocalizationCatalogEntry gJaEntries[] = {\n"
            f"{ja_entries}\n"
            "};\n"
            "static const struct GameLocalizationLocaleCatalog gJaCatalog = {\n"
            f"    gJaNodes, {len(ja_catalog.nodes)}u, {ja_catalog.root_index}u,\n"
            f"    gJaBlob, {len(ja_catalog.compressed_blob)}u,\n"
            f"    gJaEntries, {target_count}u, {max_decoded}u, {target_count}u, 0u, 0u\n"
            "};\n"
            "const struct GameLocalizationLocaleCatalog *const\n"
            "    gGameLocalizationCatalogs[GAME_LOCALIZATION_LOCALE_COUNT] = {\n"
            "        &gJaCatalog,\n"
            "        0\n"
            "    };\n"
            "const struct GameLocalizationDisplayAlias gGameLocalizationJaDisplayAliases[] = {{0}};\n"
            "const struct GameLocalizationDisplayAlias gGameLocalizationZhHansDisplayAliases[] = {{0}};\n",
            encoding="ascii",
        )

        driver_c = BUILD_DIR / "choice_decoder_driver.c"
        driver_c.write_text(
            '#include "global.h"\n'
            "#include <stdio.h>\n"
            "#include <string.h>\n"
            '#include "bmmind.h"\n'
            '#include "cgtext.h"\n'
            '#include "hardware.h"\n'
            '#include "helpbox.h"\n'
            '#include "localized_game_text.h"\n'
            '#include "scene.h"\n'
            '#include "text_utf8.h"\n\n'
            "extern struct TalkState *sTalkState;\n"
            "extern int gHelpbox_2[];\n"
            "extern int gTextIds_AskExit[];\n"
            "extern struct ChoiceEntryInfo gYesNoTalkChoice[2];\n"
            "extern struct ChoiceEntryInfo gBuySellTalkChoice[2];\n\n"
            "static int sFailures = 0;\n"
            "static int sDrawCount = 0;\n"
            "static int sDrawX[8];\n"
            "static char sDrawStr[8][300];\n"
            "static union { struct YesNoChoiceProc y; struct TalkChoiceProc t; } sProc;\n"
            "u16 gBG0TilemapBuffer[0x400];\n"
            "struct LCDControlBuffer gLCDControlBuffer;\n"
            "struct ActionData gActionData;\n"
            "struct PlaySt gPlaySt;\n\n"
            "#define CHECK(cond) do { \\\n"
            "    if (!(cond)) { \\\n"
            "        printf(\"FAIL:%d: %s\\n\", __LINE__, #cond); \\\n"
            "        sFailures++; \\\n"
            "    } \\\n"
            "} while (0)\n\n"
            "ExpansionLocaleId ExpansionLocale_GetCurrent(void) { return EXPANSION_LOCALE_EN; }\n"
            "const char *GetCharTextLen(const char *str, u32 *width) {\n"
            "    struct TextUtf8Token tok;\n"
            "    const char *next = TextUtf8_Next(str, &tok);\n"
            "    *width = (tok.kind == TEXT_UTF8_TOKEN_SCALAR) ? ((tok.scalar == 'i') ? 2u : 6u) : 0u;\n"
            "    return next;\n"
            "}\n"
            "int GetStringTextLen(const char *str) {\n"
            "    u32 w = 0;\n"
            "    int total = 0;\n"
            "    while (*str != '\\0' && *str != CHFE_L_NL) {\n"
            "        str = GetCharTextLen(str, &w);\n"
            "        total += (int)w;\n"
            "    }\n"
            "    return total;\n"
            "}\n"
            "void Text_InsertDrawString(struct Text *th, int x, int color, const char *str) {\n"
            "    (void)th; (void)color;\n"
            "    sDrawX[sDrawCount] = x;\n"
            "    snprintf(sDrawStr[sDrawCount], sizeof(sDrawStr[0]), \"%s\", str);\n"
            "    sDrawCount++;\n"
            "}\n"
            "ProcPtr Proc_StartBlocking(const struct ProcCmd *scr, ProcPtr parent) {\n"
            "    (void)scr; (void)parent;\n"
            "    memset(&sProc, 0, sizeof(sProc));\n"
            "    return (ProcPtr)&sProc;\n"
            "}\n"
            "void PutText(struct Text *th, u16 *tm) { (void)th; (void)tm; }\n"
            "void BG_EnableSyncByMask(int m) { (void)m; }\n"
            "int Text_GetCursor(struct Text *th) { return th->x; }\n"
            "void SetTextFontGlyphs(int g) { (void)g; }\n"
            "void NumberToStringAscii(int n, char *b) { sprintf(b, \"%d\", n); }\n"
            "char *GetTacticianName(void) { return \"Tact\"; }\n"
            "char *GetItemName(int id) { (void)id; return \"Item\"; }\n"
            "const struct ItemData *GetItemData(int id) { (void)id; return NULL; }\n"
            "int GetItemIndex(int item) { return item & 0xFF; }\n"
            "const struct CharacterData *GetCharacterData(int id) { (void)id; return NULL; }\n\n"
            "int main(void) {\n"
            "    char small64[64];\n"
            "    char expected64[65];\n"
            "    char expected80[81];\n"
            "    char *active;\n"
            "    struct Text th;\n"
            "    static const char talkYes[] = { CHFE_L_Yes, CHFE_L_X };\n"
            "    static const char talkBuySell[] = { CHFE_L_BuySell, CHFE_L_X };\n"
            "    int boxW = 0, boxH = 0;\n\n"
            "    memset(expected64, 'i', 64); expected64[64] = '\\0';\n"
            "    memset(expected80, 'i', 80); expected80[80] = '\\0';\n\n"
            "    /* Negative control: a 64-byte buffer overflows on 64 'i' chars (65 bytes w/ NUL). */\n"
            "    GetStringFromIndexInBufferWithLimit(0x0843, small64, (u32)sizeof(small64));\n"
            "    CHECK(strcmp(small64, LOCALIZED_GAME_TEXT_MARKER_OVERFLOW) == 0);\n\n"
            "    /* Load active message into real sMsgString via GetStringFromIndex(). */\n"
            "    active = GetStringFromIndex(0x084B);\n"
            "    CHECK(strcmp(active, \"ACTIVE_PROMPT_PAYLOAD\\x01\\x19\") == 0);\n\n"
            "    /* 1. GetYesNoChoiceRequiredWidth + GetBoxDialogueSize: 64*2=128px, 80*2=160px -> 16+146+160=322px. */\n"
            "    CHECK(GetYesNoChoiceRequiredWidth(gHelpbox_2) == 322);\n"
            "    GetBoxDialogueSize(active, &boxW, &boxH);\n"
            "    CHECK(boxW == 322);\n"
            "    /* Exact 256-byte capacity boundary (255 'i' + NUL -> 510px, 'ok' -> 12px): 16+528+12=556px. */\n"
            "    CHECK(GetYesNoChoiceRequiredWidth(gTextIds_AskExit) == 556);\n\n"
            "    /* 2. StartYesNoChoiceWithLimit draws full 64-char and 80-char labels without overflow. */\n"
            "    memset(&th, 0, sizeof(th));\n"
            "    th.tile_width = 32;\n"
            "    sDrawCount = 0;\n"
            "    StartYesNoChoiceWithLimit(gHelpbox_2, &th, 0, 0, 256, 6, 1, NULL);\n"
            "    CHECK(sDrawCount == 2);\n"
            "    CHECK(strcmp(sDrawStr[0], expected64) == 0);\n"
            "    CHECK(strcmp(sDrawStr[1], expected80) == 0);\n\n"
            "    /* 3. GetStrTalkLen (GetTalkChoiceRequiredWidth) & StartTalkChoice decode both pairs cleanly. */\n"
            "    sTalkState->speakingFaceSlot = 0xFF;\n"
            "    sTalkState->activeFaceSlot = 0xFF;\n"
            "    sTalkState->config = 0;\n"
            "    sTalkState->activeWidth = 32;\n"
            "    CHECK(GetStrTalkLen(talkYes, FALSE) == 322);\n"
            "    CHECK(GetStrTalkLen(talkBuySell, FALSE) == 322);\n\n"
            "    sDrawCount = 0;\n"
            "    StartTalkChoice(gYesNoTalkChoice, &th, gBG0TilemapBuffer, 1, 1, NULL);\n"
            "    CHECK(sDrawCount == 2);\n"
            "    CHECK(strcmp(sDrawStr[0], expected64) == 0);\n"
            "    CHECK(strcmp(sDrawStr[1], expected80) == 0);\n\n"
            "    sDrawCount = 0;\n"
            "    StartTalkChoice(gBuySellTalkChoice, &th, gBG0TilemapBuffer, 1, 1, NULL);\n"
            "    CHECK(sDrawCount == 2);\n"
            "    CHECK(strcmp(sDrawStr[0], expected64) == 0);\n"
            "    CHECK(strcmp(sDrawStr[1], expected80) == 0);\n\n"
            "    /* 4. Active message in real sMsgString was NEVER clobbered by any sizing or drawing call. */\n"
            "    CHECK(strcmp(active, \"ACTIVE_PROMPT_PAYLOAD\\x01\\x19\") == 0);\n\n"
            "    if (sFailures != 0) {\n"
            "        printf(\"choice_decoder_driver: %d failure(s)\\n\", sFailures);\n"
            "        return 1;\n"
            "    }\n"
            "    puts(\"choice_decoder_driver: ok\");\n"
            "    return 0;\n"
            "}\n",
            encoding="ascii",
        )

        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-unused-parameter",
            "-no-pie",
            "-funsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u",
            "-I",
            BUILD_DIR,
            "-I",
            ROOT / "include",
        ]
        objects = []
        for source in (
            ROOT / "src" / "localized_text_codec.c",
            ROOT / "src" / "localized_game_text.c",
            ROOT / "src" / "msg.c",
            ROOT / "src" / "text_utf8.c",
            ROOT / "src" / "cgtext.c",
            ROOT / "src" / "helpbox.c",
            ROOT / "src" / "scene.c",
            fixture_c,
        ):
            out = BUILD_DIR / f"{source.stem}.realdec.o"
            self._run(common + ["-c", source, "-o", out])
            objects.append(out)

        binary = BUILD_DIR / "choice_decoder_driver"
        self._run(
            common
            + [driver_c]
            + objects
            + ["-Wl,--gc-sections", "-Wl,--unresolved-symbols=ignore-all", "-o", binary]
        )
        result = self._run([binary])
        self.assertEqual(result.stdout.strip(), "choice_decoder_driver: ok")


if __name__ == "__main__":
    unittest.main()
