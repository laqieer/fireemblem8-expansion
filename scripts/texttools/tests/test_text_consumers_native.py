"""Host-native tests for UTF-8 dialogue, CG text, and help-box consumers."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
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

    def _run_banim_talk_face_host_test(self, mode_name: str, archival: bool):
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
        self._run_banim_talk_face_host_test("modern", archival=False)
        self._run_banim_talk_face_host_test("archival", archival=True)


if __name__ == "__main__":
    unittest.main()
