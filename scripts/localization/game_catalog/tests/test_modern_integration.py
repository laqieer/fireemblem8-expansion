import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
_MAKE_JOBS = f"-j{max(1, os.cpu_count() or 1)}"
TEST_DIR = Path(__file__).resolve().parent
BUILD_ROOT = ROOT / "build/test-game-localization-modern-identity"
sys.path.insert(0, str(ROOT / "tools/gba-playtest/tests"))

from host_mode import host_only_enabled  # noqa: E402


class ModernGameLocalizationIntegrationTests(unittest.TestCase):
    def setUp(self):
        if BUILD_ROOT.exists():
            shutil.rmtree(BUILD_ROOT)
        BUILD_ROOT.mkdir(parents=True)

    def tearDown(self):
        if BUILD_ROOT.exists():
            shutil.rmtree(BUILD_ROOT)

    def _metadata_for(
        self,
        name,
        enabled_locales="en",
        default_locale="en",
        pseudo_locale="0",
    ):
        build_root = BUILD_ROOT / name
        command = [
            "make",
            "--no-print-directory",
            _MAKE_JOBS,
            "expansion-modern-game-localization-config-check",
            "MODERN_ROM_SIZE=32M",
            f"MODERN_BUILD_ROOT={build_root}",
            f"EXPANSION_ENABLED_LOCALES={enabled_locales}",
            f"EXPANSION_DEFAULT_LOCALE={default_locale}",
            f"EXPANSION_PSEUDO_LOCALE={pseudo_locale}",
        ]
        result = subprocess.run(
            command,
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        metadata_path = (
            build_root
            / "debug"
            / "aapcs"
            / "generated"
            / "expansion_build_metadata.json"
        )
        self.assertTrue(metadata_path.is_file(), result.stdout)
        return json.loads(metadata_path.read_text(encoding="utf-8")), result.stdout

    def _generated_catalog_for(self, name, enabled_locales):
        build_root = BUILD_ROOT / name
        generated_dir = build_root / "game-localization" / "generated"
        source_path = generated_dir / "game_localization_catalog.c"
        result = subprocess.run(
            [
                "make",
                "--no-print-directory",
                _MAKE_JOBS,
                str(source_path),
                "MODERN_ROM_SIZE=32M",
                f"MODERN_BUILD_ROOT={build_root}",
                f"EXPANSION_ENABLED_LOCALES={enabled_locales}",
                "EXPANSION_PSEUDO_LOCALE=" + str(int("qps-ploc" in enabled_locales.split(","))),
            ],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        return {
            "source": source_path.read_text(encoding="utf-8"),
            "config": (generated_dir / "localized_game_text_data.h").read_text(
                encoding="utf-8"
            ),
        }

    def test_real_cjk_metadata_and_fingerprint_match_effective_profiles(self):
        english, english_output = self._metadata_for("english")
        ja, ja_output = self._metadata_for("ja", "en,ja", default_locale="ja")
        zh, zh_output = self._metadata_for(
            "zh", "en,zh-Hans", default_locale="zh-Hans"
        )
        both, both_output = self._metadata_for("both", "zh-Hans,en,ja")
        with_qps, qps_output = self._metadata_for(
            "both-qps",
            "qps-ploc,zh-Hans,en,ja",
            pseudo_locale="1",
        )

        self.assertEqual(english["enabled_locales"], ["en"])
        self.assertEqual(english["enabled_locale_mask"], 1)
        self.assertEqual(ja["enabled_locales"], ["en", "ja"])
        self.assertEqual(ja["enabled_locale_mask"], 3)
        self.assertEqual(ja["default_locale"], "ja")
        self.assertEqual(ja["default_locale_id"], 1)
        self.assertEqual(zh["enabled_locales"], ["en", "zh-Hans"])
        self.assertEqual(zh["enabled_locale_mask"], 5)
        self.assertEqual(zh["default_locale"], "zh-Hans")
        self.assertEqual(zh["default_locale_id"], 2)
        self.assertEqual(both["enabled_locales"], ["en", "ja", "zh-Hans"])
        self.assertEqual(both["enabled_locale_mask"], 7)
        self.assertEqual(
            with_qps["enabled_locales"],
            ["en", "ja", "zh-Hans", "qps-ploc"],
        )
        self.assertEqual(with_qps["enabled_locale_mask"], 0x87)
        self.assertEqual(with_qps["pseudo_locale_enabled"], 1)

        self.assertNotEqual(english["config_fingerprint"], ja["config_fingerprint"])
        self.assertNotEqual(english["config_fingerprint"], zh["config_fingerprint"])
        self.assertNotEqual(english["config_fingerprint"], both["config_fingerprint"])
        self.assertNotEqual(both["config_fingerprint"], with_qps["config_fingerprint"])
        self.assertIn(
            f"fingerprint={english['config_fingerprint']} mask=1 locales=en",
            english_output,
        )
        self.assertIn(
            f"fingerprint={ja['config_fingerprint']} mask=3 locales=en,ja",
            ja_output,
        )
        self.assertIn(
            f"fingerprint={zh['config_fingerprint']} mask=5 locales=en,zh-Hans",
            zh_output,
        )
        self.assertIn(
            f"fingerprint={both['config_fingerprint']} mask=7 locales=en,ja,zh-Hans",
            both_output,
        )
        self.assertIn(
            f"fingerprint={with_qps['config_fingerprint']} mask=135 "
            "locales=en,ja,zh-Hans,qps-ploc",
            qps_output,
        )

    @unittest.skipIf(host_only_enabled(), "native catalog generation belongs to the ARM lane")
    @unittest.skipUnless(
        shutil.which(os.environ.get("MODERN_CC", "arm-none-eabi-gcc")),
        "selected ARM compiler required",
    )
    def test_modern_generation_passes_the_selected_catalog_profile(self):
        ja = self._generated_catalog_for("catalog-ja", "en,ja")
        zh = self._generated_catalog_for("catalog-zh", "en,zh-Hans")
        both = self._generated_catalog_for(
            "catalog-both", "qps-ploc,zh-Hans,en,ja"
        )

        self.assertIn("gGameLocalizationEnglishCompressedBlob[]", ja["source"])
        self.assertIn("gGameLocalizationJaCompressedBlob[]", ja["source"])
        self.assertNotIn("gGameLocalizationZhHansCompressedBlob[]", ja["source"])
        self.assertRegex(
            ja["config"],
            r"FE8_GAME_LOCALIZATION_MAX_DECODED_BYTES [1-9][0-9]*u",
        )
        self.assertIn("gGameLocalizationZhHansCompressedBlob[]", zh["source"])
        self.assertNotIn("gGameLocalizationJaCompressedBlob[]", zh["source"])
        self.assertRegex(
            zh["config"],
            r"FE8_GAME_LOCALIZATION_MAX_DECODED_BYTES [1-9][0-9]*u",
        )
        self.assertIn("gGameLocalizationEnglishCompressedBlob[]", zh["source"])
        self.assertIn("gGameLocalizationJaCompressedBlob[]", both["source"])
        self.assertIn("gGameLocalizationZhHansCompressedBlob[]", both["source"])
        self.assertEqual(
            ja["source"].count("gGameLocalizationEnglishCompressedBlob[]"), 1
        )
        self.assertEqual(
            both["source"].count("gGameLocalizationEnglishCompressedBlob[]"), 1
        )

if __name__ == "__main__":
    unittest.main()
