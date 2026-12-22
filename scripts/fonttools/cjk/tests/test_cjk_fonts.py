import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from scripts.fonttools.cjk.inventory import (
    CjkFontError,
    FONT_SOURCES,
    build_generated_files,
    _direct_talk_target_ids,
    read_sfnt_identity,
)
from scripts.fonttools.cjk.package import (
    ASSET_ROOT,
    FEHBUILDER_BASELINE_MANIFEST,
    FEHRR_SOURCES,
    archive_package,
    check_compact_assets,
    compact_asset_filenames,
    refresh_compact_asset_inventory_provenance,
)
from scripts.fonttools.cjk.resource_index import decode_index, load_index


class CjkFontTests(unittest.TestCase):
    SCRATCH = Path(__file__).resolve().parent / ".scratch"

    def test_direct_talk_inventory_is_independent_of_directory_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src"
            source.mkdir()
            (source / "uiarena.c").write_text("StartArenaDialogue(2);\n")
            (source / "bmshop.c").write_text("[SHOP_TYPE_ARMORY] = 0;\n")
            (source / "a.c").write_text("StartTalkMsg(0, 0, 15);\nStartTalkMsg(0, 0, 3);\n")
            (source / "z.c").write_text("StartTalkMsgExt(0, 0, 15, 0);\nStartTalkMsg(0, 0, 4);\n")
            original = Path.glob
            results = []
            for reverse in (False, True):
                def enumerate_paths(path, pattern):
                    values = original(path, pattern)
                    return iter(sorted(values, reverse=reverse))
                with patch.object(Path, "glob", enumerate_paths):
                    results.append(_direct_talk_target_ids(root, 16))
            self.assertEqual(results[0], results[1])
            self.assertEqual(set(results[0]), {2, 3, 4, 15})

    def test_expansion_catalog_inventory_provenance_matches_current_keys(self):
        inventory = json.loads((ROOT / "fonts/cjk/inventory.json").read_text())
        registry_path = ROOT / "texts/expansion/registry.json"
        registry = json.loads(registry_path.read_text())
        active_records = [
            record
            for record in registry["messages"]
            if record["status"] == "active"
        ]
        active_keys = {
            record["key"]
            for record in active_records
        }
        self.assertEqual(len(active_keys), len(active_records))
        catalog_paths = sorted((ROOT / "texts/expansion").glob("catalog.*.json"))
        source_paths = [registry_path, *catalog_paths]
        for path in source_paths:
            relative_path = path.relative_to(ROOT).as_posix()
            data = path.read_bytes()
            self.assertEqual(
                inventory["inputs"][relative_path],
                {
                    "byte_count": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                },
            )

        for path in catalog_paths:
            catalog = json.loads(path.read_text())
            self.assertEqual(set(catalog["strings"]), active_keys)

        expected_catalogs = [
            path.relative_to(ROOT).as_posix() for path in catalog_paths
        ]
        for locale in ("ja", "zh-Hans"):
            expansion = inventory["locales"][locale]["expansion"]
            self.assertEqual(
                expansion["active_key_count"],
                len(active_keys),
            )
            self.assertEqual(expansion["catalogs"], expected_catalogs)

    def test_canonical_authored_catalogs_are_inventory_inputs_and_fully_covered(self):
        inventory = json.loads((ROOT / "fonts/cjk/inventory.json").read_text())
        manifest_path = ROOT / "texts/locales/authored/manifest.json"
        input_paths = [
            manifest_path,
            *(
                ROOT / f"texts/locales/authored/catalog.{locale}.json"
                for locale in ("ja", "zh-Hans")
            ),
        ]
        for path in input_paths:
            relative = path.relative_to(ROOT).as_posix()
            data = path.read_bytes()
            self.assertEqual(
                inventory["inputs"][relative],
                {
                    "byte_count": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                },
            )

        for locale in ("ja", "zh-Hans"):
            catalog_path = (
                ROOT / f"texts/locales/authored/catalog.{locale}.json"
            )
            catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
            metadata = inventory["locales"][locale]["authored_game"]
            self.assertEqual(metadata["string_count"], 329)
            self.assertEqual(
                metadata["catalog"],
                catalog_path.relative_to(ROOT).as_posix(),
            )
            corpora = {
                style: set(
                    (ROOT / f"fonts/cjk/corpora/{locale}.{style}.txt").read_text(
                        encoding="utf-8"
                    )
                )
                for style in ("system", "talk")
            }
            authored_scalars = {
                character
                for text in catalog["strings"].values()
                for character in text
                if ord(character) > 0x7F and not character.isspace()
            }
            self.assertTrue(authored_scalars)
            self.assertTrue(authored_scalars <= set().union(*corpora.values()))
            compact_manifest = json.loads(
                (ROOT / "graphics/fonts/cjk/manifest.json").read_text()
            )
            for style in ("system", "talk"):
                asset = compact_manifest["assets"][f"{locale}.{style}"]
                codepoints = (
                    ROOT / asset["codepoints"]["path"]
                ).read_bytes()
                values = set(
                    struct.unpack(
                        f"<{asset['glyph_count']}I",
                        codepoints,
                    )
                )
                self.assertEqual(values, set(map(ord, corpora[style])))

    def test_inventory_counts_tokens_and_spacing_contract(self):
        inventory = json.loads((ROOT / "fonts/cjk/inventory.json").read_text())
        self.assertEqual(inventory["union"]["spacing_scalars"], ["U+3000"])
        locale_scalars = {}
        for locale in ("ja", "zh-Hans"):
            record = inventory["locales"][locale]
            expected_source_count = (
                record["glyph_scalar_count"]
                + len(record["spacing_scalars"])
                + len(record["nonrendering_scalars"])
            )
            self.assertEqual(
                record["source_non_ascii_scalar_count"],
                expected_source_count,
            )
            for style in ("system", "talk"):
                corpus = (
                    ROOT / f"fonts/cjk/corpora/{locale}.{style}.txt"
                ).read_text()
                self.assertTrue(corpus)
                self.assertFalse(any(character.isspace() for character in corpus))
                self.assertEqual(
                    tuple(map(ord, corpus)),
                    tuple(sorted(set(map(ord, corpus)))),
                )
                self.assertNotIn("[CTRL:", corpus)
                self.assertEqual(
                    len(corpus), record["styles"][style]["glyph_scalar_count"]
                )
            locale_scalars[locale] = set().union(
                *(
                    set(
                        map(
                            ord,
                            (ROOT / f"fonts/cjk/corpora/{locale}.{style}.txt").read_text(),
                        )
                    )
                    for style in ("system", "talk")
                )
            )
            self.assertNotEqual(
                (ROOT / f"fonts/cjk/corpora/{locale}.system.txt").read_bytes(),
                (ROOT / f"fonts/cjk/corpora/{locale}.talk.txt").read_bytes(),
            )
            usage = record["runtime_usage"]
            expected_record_count = (
                usage["game_target_count"]
                + record["expansion"]["active_key_count"]
                + 2
            )
            self.assertEqual(usage["record_count"], expected_record_count)
            self.assertEqual(
                usage["expansion_key_count"],
                record["expansion"]["active_key_count"],
            )
            self.assertEqual(usage["unclassified_count"], 0)
            self.assertGreater(usage["classifications"]["both"], 0)

        union = set(map(ord, (ROOT / "fonts/cjk/corpora/union.txt").read_text()))
        self.assertEqual(union, set().union(*locale_scalars.values()))
        self.assertEqual(len(union), inventory["union"]["glyph_scalar_count"])
        self.assertEqual(
            inventory["union"]["source_non_ascii_scalar_count"],
            inventory["union"]["glyph_scalar_count"]
            + len(inventory["union"]["spacing_scalars"]),
        )
        self.assertIn(0x5019, locale_scalars["ja"])
        self.assertIn(0x5019, locale_scalars["zh-Hans"])
        self.assertIn(0x8A3A, locale_scalars["ja"])
        self.assertIn(0x8BCA, locale_scalars["zh-Hans"])

    def test_runtime_usage_registry_covers_every_string_without_reunion(self):
        usage = load_index(ROOT / "fonts/cjk/runtime_usage.json")
        inventory = json.loads((ROOT / "fonts/cjk/inventory.json").read_text())
        self.assertEqual(
            usage["policy"],
            {
                "description_strings_are_both": True,
                "every_supported_runtime_string_is_classified": True,
                "unclassified_strings_are_forbidden": True,
            },
        )
        for locale in ("ja", "zh-Hans"):
            data = usage["locales"][locale]
            expected = inventory["locales"][locale]["runtime_usage"]
            self.assertEqual(len(data["records"]), expected["record_count"])
            self.assertEqual(data["summary"], expected)
            self.assertEqual(data["summary"]["unclassified_count"], 0)
            self.assertTrue(
                all(record["styles"] in (["system"], ["talk"], ["system", "talk"])
                    for record in data["records"])
            )
            by_id = {record["id"]: record for record in data["records"]}
            for target in ("game:0x08BC", "game:0x08BD", "game:0x08D3"):
                self.assertIn("talk", by_id[target]["styles"], (locale, target))
            talk = set(
                (ROOT / f"fonts/cjk/corpora/{locale}.talk.txt").read_text()
            )
            if locale == "zh-Hans":
                self.assertTrue({"售", "周"} <= talk)

    def test_inventory_regeneration_is_byte_identical(self):
        ctx_path = (
            ROOT
            / "build/expansion-modern-locale-en-ja-zh-hans/release/aapcs/selected-text-inputs.json"
        )
        if not ctx_path.is_file():
            subprocess.run(
                ["make", "-f", "cjk_fonts.mk", "cjk-fonts-prepare-observations"],
                cwd=ROOT,
                check=True,
            )
        original = Path.glob
        forward = None
        for reverse in (False, True):
            def enumerate_paths(path, pattern):
                values = original(path, pattern)
                if path == ROOT / "src" and pattern == "*.c":
                    return iter(sorted(values, reverse=reverse))
                return values
            with patch.object(Path, "glob", enumerate_paths):
                generated = build_generated_files(ROOT, compile_context_path=ctx_path)
            with self.subTest(reverse=reverse):
                if forward is None:
                    forward = generated
                self.assertEqual(generated, forward)
                for relative_path, expected in generated.items():
                    self.assertEqual(
                        (ROOT / relative_path).read_bytes(),
                        expected,
                        relative_path,
                    )

    def test_compiled_observations_include_symbolic_textshow_and_exclude_inactive_tutorial(self):
        """PR #531 Review 6361875154 finding 4938239477: CJK inventory targets wire --compile-context."""
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled CJK inventory observation")

        # 1. Verify normal cjk_fonts.mk producer/check targets (and bare default goal) wire
        #    --compile-context and expansion-modern-text-observations without measured catalogs.
        plans: dict[str, str] = {}
        for target in ("cjk-fonts-generate-inventory", "cjk-fonts-check"):
            plan = subprocess.run(
                ["make", "-f", "cjk_fonts.mk", "-n", target],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            plans[target] = plan
            self.assertIn("expansion-modern-text-observations", plan, target)
            self.assertIn("--compile-context", plan, target)
            self.assertIn("FE8_PROJECT=default", plan, target)
            self.assertIn("FE8_PROJECT_PROFILE=default", plan, target)
            self.assertIn("MODERN_ROM_SIZE=32M", plan, target)
            self.assertIn('EXPANSION_ENABLED_LOCALES="en,ja,zh-Hans"', plan, target)
            self.assertNotIn("EXPANSION_ENABLED_LOCALES=en\n", plan, target)
            self.assertNotIn("game_localization_catalog", plan, target)

        default_plan = subprocess.run(
            ["make", "-f", "cjk_fonts.mk", "-n"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        self.assertIn("expansion-modern-text-observations", default_plan)
        self.assertIn("-m scripts.fonttools.cjk check", default_plan)
        self.assertIn("--compile-context", default_plan)
        self.assertNotIn("game_localization_catalog", default_plan)
        _norm_pid = lambda text: re.sub(r'--invoker-pid "\d+"', '--invoker-pid "<PID>"', text)
        self.assertEqual(_norm_pid(default_plan), _norm_pid(plans["cjk-fonts-check"]))

        # 2. Verify active symbolic TEXTSHOW(MSG_LINE) is included in the Talk glyph corpus
        #    while an inactive #if 0 tutorial literal is excluded when compiled observations
        #    are passed, whereas raw-source discovery omits the symbolic reference and includes
        #    the inactive tutorial literal.
        from scripts.fonttools.cjk.inventory import collect_inventory
        from scripts.localization.game_catalog.tests.test_renderer_qualification import (
            _write_minimal_fixture,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )

        self.SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".obs_inv_", dir=self.SCRATCH) as tmp:
            work = Path(tmp)
            # Targets 0..3: filler; Target 4: active symbolic TEXTSHOW(MSG_LINE) with unique glyph '鶴'/'鹤';
            # Target 5: inactive #if 0 tutorial literal with unique glyph '龜'/'龟'.
            fix = _write_minimal_fixture(
                work / "fix",
                en_texts=[
                    ("MSG_000", "[X]"),
                    ("MSG_001", "A[X]"),
                    ("MSG_002", "B[X]"),
                    ("MSG_003", "C[X]"),
                    ("MSG_004", "Active line[X]"),
                    ("MSG_005", "Inactive tutorial[X]"),
                ],
                ja_texts=["あ", "い", "う", "え", "鶴", "龜"],
            )
            fix["zh_indexed"].write_text(
                "#0x0000\n啊\n#0x0001\n一\n#0x0002\n二\n#0x0003\n三\n#0x0004\n鹤\n#0x0005\n龟\n",
                encoding="utf-8",
            )
            ev_dir = work / "events"
            ev_dir.mkdir()
            ev_hdr = ev_dir / "sym-eventscript.h"
            ev_hdr.write_text(
                "CONST_DATA EventScr EvSymTalk[] = {\n"
                "    TEXTSTART\n"
                "    TEXTSHOW(MSG_LINE)\n"
                "    TEXTEND\n"
                "    REMA\n"
                "#ifdef INACTIVE_TUTORIAL_GUARD\n"
                "    TEXTSTART\n"
                "    TEXTSHOW(0x0005)\n"
                "    TEXTEND\n"
                "    REMA\n"
                "#endif\n"
                "    NoFade\n"
                "    ENDA\n"
                "};\n",
                encoding="ascii",
            )
            ev_src = work / "sym_ev.c"
            ev_src.write_text(
                '#include "global.h"\n'
                '#include "eventscript.h"\n'
                '#include "EAstdlib.h"\n'
                '#include "eventcall.h"\n'
                "#define MSG_LINE 4\n"
                '#include "events/sym-eventscript.h"\n',
                encoding="ascii",
            )
            ctx_path = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/sym_ev.c",
                        source_path=ev_src,
                        object_path=work / "sym_ev.o",
                        extra_flags=("-O0", "-g2", f"-I{work}"),
                    )
                ],
            )
            overrides = {
                "english_texts_path": fix["texts"],
                "english_definitions_path": fix["defs"],
                "ja_indexed_path": fix["ja_indexed"],
                "ja_raw_path": fix["ja_raw"],
                "zh_indexed_path": fix["zh_indexed"],
                "zh_raw_path": fix["zh_raw"],
                "mapping_path": fix["mapping"],
                "target_header_path": fix["header"],
                "authored_paths": {},
                "ja_raw_expected_repository": None,
                "ja_raw_expected_revision": None,
            }
            inv = collect_inventory(
                ROOT,
                compile_context_path=ctx_path,
                observations_dir=work / "obs",
                catalog_overrides=overrides,
            )
            ja_talk = set(inv["locale_glyphs"]["ja"]["talk"])
            zh_talk = set(inv["locale_glyphs"]["zh-Hans"]["talk"])
            # Active symbolic TEXTSHOW(MSG_LINE) MUST be in Talk corpus!
            self.assertIn(ord("鶴"), ja_talk)
            self.assertIn(ord("鹤"), zh_talk)
            # Inactive #if 0 TEXTSHOW(5) MUST NOT be in Talk corpus!
            self.assertNotIn(ord("龜"), ja_talk)
            self.assertNotIn(ord("龟"), zh_talk)
            # Confirm runtime usage records classify 0x0004 as talk and 0x0005 as system-only (not talk)!
            ja_by_id = {
                r["id"]: r for r in inv["runtime_usage"]["ja"]["records"]
            }
            self.assertIn("talk", ja_by_id["game:0x0004"]["styles"])
            self.assertNotIn("talk", ja_by_id["game:0x0005"]["styles"])
            # Contrast: raw-source event scan on the exact same header misses symbolic MSG_LINE
            # and spuriously admits the inactive #if 0 TEXTSHOW(5) literal.
            from scripts.localization.game_locales.width_contract import (
                classify_targets,
                load_width_registry,
            )
            raw_cls, _ = classify_targets(
                ROOT,
                target_count=6,
                registry=load_width_registry(ROOT / "texts/locales/mapping/text_width_contexts.json"),
                event_root=ev_dir,
                compiled_direct_system={},
                compiled_direct_talk={},
                compiled_direct_box={},
                compiled_direct_helpbox={},
                compiled_direct_cg={},
                compiled_direct_subtitle={},
                fixed_label_ids=(),
                description_target_ids=(),
            )
            self.assertFalse(any(r.style == "talk" for r in raw_cls[4]))
            self.assertTrue(any(r.style == "talk" for r in raw_cls[5]))

    def test_missing_compile_context_fails_closed_for_inventory_and_runtime_usage_repack(self):
        """PR #531 Round-57 finding 4939267332: never fall back to raw-source scanning."""
        from scripts.fonttools.cjk.inventory import (
            _runtime_catalog_usage,
            check_generated_files,
            collect_inventory,
            write_generated_files,
        )
        from scripts.fonttools.cjk.package import write_resource_index

        for call in (
            lambda: _runtime_catalog_usage(ROOT, "ja"),
            lambda: collect_inventory(ROOT),
            lambda: build_generated_files(ROOT),
            lambda: check_generated_files(ROOT),
            lambda: write_generated_files(ROOT),
            lambda: write_resource_index(ROOT, "runtime-usage", packed=True),
        ):
            with self.assertRaisesRegex(CjkFontError, "--compile-context"):
                call()

        self.SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".fail_closed_", dir=self.SCRATCH) as tmp:
            root = Path(tmp)
            for relative in ("fonts/cjk", "graphics/fonts/cjk"):
                shutil.copytree(ROOT / relative, root / relative)
            tracked_paths = (
                "fonts/cjk/runtime_usage.json",
                "fonts/cjk/inventory.json",
                "graphics/fonts/cjk/manifest.json",
            )
            before = {p: (root / p).read_bytes() for p in tracked_paths}

            for argv in (
                ["--root", str(root), "generate-inventory"],
                ["--root", str(root), "check"],
                [
                    "--root", str(root), "repack-index",
                    "--index", "runtime-usage", "--format", "plain",
                ],
            ):
                with self.subTest(argv=argv):
                    result = subprocess.run(
                        [sys.executable, "-B", "-m", "scripts.fonttools.cjk", *argv],
                        cwd=ROOT,
                        capture_output=True,
                        text=True,
                        timeout=60,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("--compile-context", result.stderr)
                    self.assertEqual(
                        {p: (root / p).read_bytes() for p in tracked_paths},
                        before,
                    )

            # FEHRR repacking does not classify runtime inventory and stays usable without --compile-context.
            fehrr_result = subprocess.run(
                [
                    sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                    "--root", str(root), "repack-index",
                    "--index", "fehrr", "--format", "packed",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(fehrr_result.returncode, 0, fehrr_result.stdout + fehrr_result.stderr)

    def test_repack_runtime_usage_threads_selected_catalog_overrides(self):
        """PR #531 Round-57 finding 4939267387: repack-index threads --english-texts/--target-header/--mapping/--authored."""
        from scripts.fonttools.cjk.resource_index import ENVELOPE_KIND
        from scripts.localization.game_catalog import build as catalog

        ctx_path = (
            ROOT
            / "build/expansion-modern-locale-en-ja-zh-hans/release/aapcs/selected-text-inputs.json"
        )
        if not ctx_path.is_file():
            subprocess.run(
                ["make", "-f", "cjk_fonts.mk", "cjk-fonts-prepare-observations"],
                cwd=ROOT,
                check=True,
            )

        self.SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".repack_sel_", dir=self.SCRATCH) as tmp:
            work = Path(tmp)
            root = work / "root"
            for relative in (
                "fonts/cjk", "graphics/fonts/cjk", "src", "include",
                "texts", "assets", "reports",
            ):
                shutil.copytree(
                    ROOT / relative,
                    root / relative,
                    ignore=shutil.ignore_patterns("*.o", "__pycache__"),
                )
            for git_args in (("init", "--quiet"), ("add", "--", "src", "include")):
                subprocess.run(["git", "-C", str(root), *git_args], check=True)

            custom_dir = work / "custom"
            custom_dir.mkdir()
            custom_texts = custom_dir / "texts.txt"
            shutil.copy2(root / catalog.DEFAULT_ENGLISH_TEXTS_PATH, custom_texts)
            custom_header = custom_dir / "msg.h"
            shutil.copy2(root / catalog.DEFAULT_TARGET_HEADER_PATH, custom_header)

            mapping = json.loads((root / catalog.DEFAULT_MAPPING_PATH).read_bytes())
            self.assertNotEqual(mapping["rows"][1]["source"].get("kind"), "authored")
            mapping["rows"][1]["source"] = {
                "kind": "authored",
                "translation_key": "selected_repack_override",
            }
            custom_mapping = custom_dir / "mapping.json"
            custom_mapping.write_text(json.dumps(mapping), encoding="utf-8")

            custom_authored = {}
            for locale in ("ja", "zh-Hans"):
                doc = json.loads((root / catalog.DEFAULT_AUTHORED_PATHS[locale]).read_bytes())
                doc["strings"]["selected_repack_override"] = "一一"
                doc["target_count"] = len(doc["strings"])
                dest = custom_dir / f"catalog.{locale}.json"
                dest.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                custom_authored[locale] = dest

            selected_flags = [
                "--compile-context", str(ctx_path),
                "--english-texts", str(custom_texts),
                "--target-header", str(custom_header),
                "--mapping", str(custom_mapping),
                "--authored", f"ja={custom_authored['ja']}",
                "--authored", f"zh-Hans={custom_authored['zh-Hans']}",
            ]

            gen_res = subprocess.run(
                [
                    sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                    "--root", str(root), "generate-inventory", *selected_flags,
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=180,
            )
            self.assertEqual(gen_res.returncode, 0, gen_res.stdout + gen_res.stderr)

            ref_res = subprocess.run(
                [
                    sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                    "--root", str(root), "refresh-provenance",
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(ref_res.returncode, 0, ref_res.stdout + ref_res.stderr)

            usage_path = root / "fonts/cjk/runtime_usage.json"
            usage_doc = decode_index(usage_path.read_bytes())
            self.assertEqual(
                usage_doc["locales"]["ja"]["records"][1]["mapping_source_kind"],
                "authored",
            )

            # Without selected catalog overrides, repack-index checks against the stock catalog and rejects.
            owned = (
                "fonts/cjk/runtime_usage.json",
                "fonts/cjk/inventory.json",
                "graphics/fonts/cjk/manifest.json",
            )
            before = {p: (root / p).read_bytes() for p in owned}
            stock_repack = subprocess.run(
                [
                    sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                    "--root", str(root), "repack-index",
                    "--index", "runtime-usage", "--format", "plain",
                    "--compile-context", str(ctx_path),
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=180,
            )
            self.assertEqual(stock_repack.returncode, 1)
            self.assertIn("error:", stock_repack.stderr)
            self.assertEqual({p: (root / p).read_bytes() for p in owned}, before)

            # With selected catalog overrides, repack-index succeeds for both plain and packed formats.
            for fmt in ("plain", "packed"):
                with self.subTest(format=fmt):
                    repack_res = subprocess.run(
                        [
                            sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                            "--root", str(root), "repack-index",
                            "--index", "runtime-usage", "--format", fmt,
                            *selected_flags,
                        ],
                        cwd=ROOT, capture_output=True, text=True, timeout=180,
                    )
                    self.assertEqual(
                        repack_res.returncode, 0, repack_res.stdout + repack_res.stderr
                    )
                    stored = usage_path.read_bytes()
                    self.assertEqual(
                        json.loads(stored).get("kind") == ENVELOPE_KIND,
                        fmt == "packed",
                    )
                    self.assertEqual(decode_index(stored), usage_doc)
                    chk_res = subprocess.run(
                        [
                            sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                            "--root", str(root), "check", *selected_flags,
                        ],
                        cwd=ROOT, capture_output=True, text=True, timeout=180,
                    )
                    self.assertEqual(
                        chk_res.returncode, 0, chk_res.stdout + chk_res.stderr
                    )

    def test_cjk_check_rejects_missing_dependent_metrics_or_final_report(self):
        """PR #531 Round-59 findings 4940282899 & 4940282958: missing reports must fail `_check`."""
        ctx_path = (
            ROOT
            / "build/expansion-modern-locale-en-ja-zh-hans/release/aapcs/selected-text-inputs.json"
        )
        if not ctx_path.is_file():
            subprocess.run(
                ["make", "-f", "cjk_fonts.mk", "cjk-fonts-prepare-observations"],
                cwd=ROOT,
                check=True,
            )

        self.SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".missing_rep_", dir=self.SCRATCH) as tmp:
            root = Path(tmp)
            for relative in (
                "fonts/cjk", "graphics/fonts/cjk", "src", "include",
                "texts", "assets", "reports",
            ):
                shutil.copytree(
                    ROOT / relative,
                    root / relative,
                    ignore=shutil.ignore_patterns("*.o", "__pycache__"),
                )
            for git_args in (("init", "--quiet"), ("add", "--", "src", "include")):
                subprocess.run(["git", "-C", str(root), *git_args], check=True)

            check_cmd = [
                sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                "--root", str(root), "check",
                "--compile-context", str(ctx_path),
            ]
            # Baseline with all three dependent reports succeeds.
            ok_res = subprocess.run(
                check_cmd, cwd=ROOT, capture_output=True, text=True, timeout=180
            )
            self.assertEqual(ok_res.returncode, 0, ok_res.stdout + ok_res.stderr)

            fixed_path = root / "texts/locales/mapping/fixed_width_label_metrics.json"
            ending_path = root / "texts/locales/mapping/ending_layout_metrics.json"
            final_path = root / "texts/locales/mapping/final_mapping_report.json"
            orig_fixed = fixed_path.read_bytes()
            orig_ending = ending_path.read_bytes()
            orig_final = final_path.read_bytes()

            # Deleting fixed_width_label_metrics.json (even with a stale JA hash in
            # ending_layout_metrics.json) must fail loudly instead of skipping consistency.
            fixed_path.unlink()
            stale_ending = json.loads(orig_ending)
            stale_ending["font_inputs"]["ja"]["widths_sha256"] = "0" * 64
            ending_path.write_text(json.dumps(stale_ending), encoding="utf-8")
            res_no_fixed = subprocess.run(
                check_cmd, cwd=ROOT, capture_output=True, text=True, timeout=180
            )
            self.assertEqual(res_no_fixed.returncode, 1)
            self.assertIn("fixed_width_label_metrics.json", res_no_fixed.stderr)
            fixed_path.write_bytes(orig_fixed)
            ending_path.write_bytes(orig_ending)

            # Deleting ending_layout_metrics.json must also fail loudly.
            ending_path.unlink()
            res_no_ending = subprocess.run(
                check_cmd, cwd=ROOT, capture_output=True, text=True, timeout=180
            )
            self.assertEqual(res_no_ending.returncode, 1)
            self.assertIn("ending_layout_metrics.json", res_no_ending.stderr)
            ending_path.write_bytes(orig_ending)

            # Deleting final_mapping_report.json must also fail loudly.
            final_path.unlink()
            res_no_final = subprocess.run(
                check_cmd, cwd=ROOT, capture_output=True, text=True, timeout=180
            )
            self.assertEqual(res_no_final.returncode, 1)
            self.assertIn("final_mapping_report.json", res_no_final.stderr)
            final_path.write_bytes(orig_final)

    def test_font_identity_license_and_hash_pins(self):
        sources = json.loads((ROOT / "fonts/cjk/font-sources.json").read_text())
        self.assertEqual(sources["license"]["license_id"], "OFL-1.1")
        for locale, expected in FONT_SOURCES.items():
            path = ROOT / expected["path"]
            data = path.read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected["sha256"])
            self.assertEqual(len(data), expected["byte_length"])
            identity = read_sfnt_identity(data)
            self.assertEqual(identity["family"], expected["family"])
            self.assertEqual(identity["version"], expected["version"])
            self.assertIn("Open Font License", identity["license"])
            self.assertEqual(
                sources["fonts"][locale]["source_url"],
                expected["source_url"],
            )

    def test_compact_asset_validation_is_deterministic(self):
        first = check_compact_assets(ROOT)
        second = check_compact_assets(ROOT)
        self.assertEqual(first, second)

    def test_inventory_provenance_refresh_requires_unchanged_font_oracle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "fonts/cjk/reports").mkdir(parents=True)
            shutil.copytree(
                ROOT / "fonts/cjk/corpora",
                root / "fonts/cjk/corpora",
            )
            shutil.copytree(
                ROOT / "fonts/cjk/febuilder-baseline",
                root / "fonts/cjk/febuilder-baseline",
            )
            for relative_path in (
                "fonts/cjk/inventory.json",
                "fonts/cjk/febuilder-manifest.json",
                FEHBUILDER_BASELINE_MANIFEST,
                FEHBUILDER_BASELINE_MANIFEST,
                "fonts/cjk/reports/febuilder-generation-report.json",
                "fonts/cjk/reports/febuilder-gates.json",
                FEHRR_SOURCES,
            ):
                shutil.copy2(ROOT / relative_path, root / relative_path)
            shutil.copytree(
                ROOT / "graphics/fonts/cjk",
                root / "graphics/fonts/cjk",
            )

            manifest_path = root / "graphics/fonts/cjk/manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["sources"]["inventory"]["sha256"] = "0" * 64
            manifest_path.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True)
                + "\n",
                encoding="utf-8",
            )

            refresh_compact_asset_inventory_provenance(root)
            refreshed = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(
                refreshed["sources"]["inventory"]["sha256"],
                hashlib.sha256(
                    (root / "fonts/cjk/inventory.json").read_bytes()
                ).hexdigest(),
            )

            corpus_path = root / "fonts/cjk/corpora/ja.system.txt"
            corpus_path.write_text(
                corpus_path.read_text(encoding="utf-8") + "追",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                CjkFontError,
                "scalars must be sorted and unique|corpus SHA-256 mismatch",
            ):
                refresh_compact_asset_inventory_provenance(root)

    def test_compact_assets_use_typed_extensions_and_existing_manifest_paths(self):
        manifest = json.loads(
            (ROOT / ASSET_ROOT / "manifest.json").read_text()
        )
        for path in (ROOT / ASSET_ROOT).iterdir():
            self.assertNotEqual(path.suffix, ".bin", path)
        for prefix, asset in manifest["assets"].items():
            expected_suffixes = {
                "codepoints": ".codepoints.u32le",
                "widths": ".widths.u8",
                "bitmap": ".glyphs.2bpp",
            }
            for kind, filename in compact_asset_filenames(prefix).items():
                self.assertTrue(filename.endswith(expected_suffixes[kind]), filename)
                relative_path = f"{ASSET_ROOT}/{filename}"
                self.assertEqual(asset[kind]["path"], relative_path)
                self.assertTrue((ROOT / relative_path).is_file(), relative_path)

    def test_febuilder_gate_counts_follow_current_manifest(self):
        manifest = json.loads(
            (ROOT / FEHBUILDER_BASELINE_MANIFEST).read_text()
        )
        gates = json.loads(
            (ROOT / "fonts/cjk/reports/febuilder-gates.json").read_text()
        )
        report = json.loads(
            (ROOT / "fonts/cjk/reports/febuilder-generation-report.json").read_text()
        )
        expected_rows = sum(job["scalarCount"] for job in report["jobs"])
        for gate in gates["gates"].values():
            self.assertEqual(gate["job_count"], len(manifest["jobs"]))
            self.assertEqual(gate["row_count"], expected_rows)

    def test_aggregate_maps_widths_and_bitmaps_are_valid(self):
        manifest = json.loads(
            (ROOT / "graphics/fonts/cjk/manifest.json").read_text()
        )
        fehrr_lock = load_index(ROOT / FEHRR_SOURCES)
        source_scalars = {
            prefix: {
                int(row["scalar"][2:], 16)
                for row in asset["glyphs"]
            }
            for prefix, asset in fehrr_lock["assets"].items()
        }
        self.assertEqual(
            manifest["spacing_scalars"],
            [
                {
                    "advance": 16,
                    "bitmap": None,
                    "locales": ["ja", "zh-Hans"],
                    "runtime_styles": ["system", "talk"],
                    "scalar": "U+3000",
                }
            ],
        )
        payload_total = 0
        aligned_total = 0
        for name, asset in manifest["assets"].items():
            count = asset["glyph_count"]
            codepoints = (ROOT / asset["codepoints"]["path"]).read_bytes()
            widths = (ROOT / asset["widths"]["path"]).read_bytes()
            glyphs = (ROOT / asset["bitmap"]["path"]).read_bytes()
            values = struct.unpack(f"<{count}I", codepoints)
            self.assertEqual(values, tuple(sorted(set(values))), name)
            self.assertEqual(len(widths), count)
            self.assertTrue(all(1 <= width <= 16 for width in widths), name)
            self.assertEqual(len(glyphs), count * 64)
            for index, scalar in enumerate(values):
                if not any(glyphs[index * 64 : (index + 1) * 64]):
                    self.assertIn(scalar, source_scalars[name], (name, scalar))
            for kind in ("codepoints", "widths", "bitmap"):
                data = (ROOT / asset[kind]["path"]).read_bytes()
                payload_total += len(data)
                aligned_total += (len(data) + 3) & ~3
                self.assertEqual(
                    hashlib.sha256(data).hexdigest(),
                    asset[kind]["sha256"],
                )
        self.assertEqual(manifest["rom_budget"]["payload_bytes"], payload_total)
        self.assertEqual(
            manifest["rom_budget"]["four_byte_aligned_blob_bytes"],
            aligned_total,
        )

    def test_fehrr_priority_lock_preserves_source_widths_and_fallbacks(self):
        manifest = json.loads((ROOT / "graphics/fonts/cjk/manifest.json").read_text())
        lock_data = (ROOT / FEHRR_SOURCES).read_bytes()
        lock = decode_index(lock_data)
        priority = manifest["sources"]["fehrr_priority"]
        self.assertEqual(priority["path"], FEHRR_SOURCES)
        self.assertEqual(priority["sha256"], hashlib.sha256(lock_data).hexdigest())
        self.assertEqual(
            priority["policy"],
            (
                "same-game same-style FEHRR glyph first; same-game cross-style "
                "FEHRR glyph second; pinned FEHRR supplemental style tier third; "
                "verified FEBuilder baseline fallback last"
            ),
        )
        self.assertEqual(lock["source"]["repository"], "https://github.com/laqieer/FEHRR.git")
        self.assertEqual(len(lock["source"]["commit"]), 40)
        self.assertEqual(
            lock["selection_policy"],
            priority["policy"],
        )
        for name, asset in lock["assets"].items():
            counts = asset["selection_counts"]
            self.assertEqual(
                asset["glyph_count"],
                counts["same_game_same_style"]
                + counts["same_game_cross_style"]
                + counts["fehrr_supplemental"],
            )
            self.assertEqual(
                asset["glyph_count"] + counts["febuilder_fallback"],
                manifest["assets"][name]["glyph_count"],
            )
            self.assertGreaterEqual(counts["same_game_cross_style"], 0)
            self.assertEqual(
                len(asset["febuilder_fallbacks"]),
                counts["febuilder_fallback"],
            )
        self.assertEqual(
            manifest["assets"]["zh-Hans.talk"]["source_priority"][
                "febuilder_fallback"
            ],
            1,
        )
        self.assertEqual(
            lock["assets"]["zh-Hans.talk"]["febuilder_fallbacks"],
            [
                {
                    "reason": "absent from configured FEHRR style tiers",
                    "scalar": "U+FF05",
                }
            ],
        )
        supplemental = {
            row["scalar"]
            for asset in lock["assets"].values()
            for row in asset["glyphs"]
            if row["selection_kind"] == "fehrr_supplemental"
        }
        self.assertIn("U+7FD4", supplemental)  # 翔
        self.assertIn("U+8BCA", supplemental)  # 诊
        ja_talk_middle_dot = next(
            row
            for row in lock["assets"]["ja.talk"]["glyphs"]
            if row["scalar"] == "U+30FB"
        )
        self.assertEqual(ja_talk_middle_dot["selection_kind"], "same_game_cross_style")
        self.assertEqual(
            ja_talk_middle_dot["filename"],
            "glyph/fe8j/FontItem_E383BB.png",
        )
        self.assertIn(
            {
                "filename": "FontText_E383BB.png",
                "ignored_line": 3627,
                "ignored_width": 1,
                "scalar": "U+30FB",
                "selected_line": 1758,
                "selected_width": 7,
                "source_locale": "fe8j",
                "source_style": "text",
            },
            lock["duplicate_width_resolution"]["conflicts"],
        )
        self.assertEqual(check_compact_assets(ROOT), check_compact_assets(ROOT))

    def test_font_domain_contains_no_committed_package_archive(self):
        tracked = subprocess.run(
            (
                "git",
                "ls-files",
                "-z",
                "--",
                "fonts/cjk",
                "graphics/fonts/cjk",
                "scripts/fonttools/cjk",
                "cjk_fonts.mk",
                "docs/cjk_fonts.md",
            ),
            cwd=ROOT,
            check=True,
            stdout=subprocess.PIPE,
        ).stdout.decode("utf-8")
        for relative_path in filter(None, tracked.split("\0")):
            path = ROOT / relative_path
            self.assertNotEqual(path.suffix.lower(), ".zip", path)
            with path.open("rb") as source:
                signature = source.read(4)
            self.assertNotIn(
                signature,
                (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
                path,
            )

    def test_package_zip_writer_is_byte_deterministic(self):
        self.SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix=".archive_",
            dir=self.SCRATCH,
        ) as temporary:
            base = Path(temporary)
            package = base / "package"
            package.mkdir()
            (package / "b.bin").write_bytes(b"b")
            (package / "a.bin").write_bytes(b"a")
            first = archive_package(package, base / "first.zip")
            second = archive_package(package, base / "second.zip")
            self.assertEqual(first, second)

    def test_cjk_prepare_observations_uses_localized_font_profile_and_default_project(self):
        """PR #531 Review 6367741677 findings 4943151005 & 4943151236:
        cjk_fonts.mk must prepare observations under the localized font profile
        (FE8_LOCALIZED_FONT_ENABLED=1) and explicitly select FE8_PROJECT=default
        even when FE8_PROJECT=restoration-of-grado is set externally.
        """
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled CJK inventory observation")

        # 1. Outer FE8_PROJECT=restoration-of-grado (env var and Make CLI) must still
        #    prepare and check the default framework context under FE8_PROJECT=default.
        env_grado = dict(os.environ)
        env_grado["FE8_PROJECT"] = "restoration-of-grado"
        env_grado["FE8_PROJECT_PROFILE"] = "primary"
        env_plan = subprocess.run(
            ["make", "-f", "cjk_fonts.mk", "-n", "cjk-fonts-check"],
            cwd=ROOT,
            env=env_grado,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        self.assertIn("FE8_PROJECT=default", env_plan)
        self.assertIn("FE8_PROJECT_PROFILE=default", env_plan)
        self.assertIn(
            'build/expansion-modern-locale-en-ja-zh-hans/release/aapcs/selected-text-inputs.json',
            env_plan,
        )
        self.assertNotIn("projects/restoration-of-grado", env_plan)

        cli_plan = subprocess.run(
            [
                "make", "-f", "cjk_fonts.mk", "-n", "cjk-fonts-check",
                "FE8_PROJECT=restoration-of-grado", "FE8_PROJECT_PROFILE=primary",
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        self.assertIn("FE8_PROJECT=default", cli_plan)
        self.assertIn("FE8_PROJECT_PROFILE=default", cli_plan)
        self.assertNotIn("projects/restoration-of-grado", cli_plan)

        # Real execution under outer FE8_PROJECT=restoration-of-grado succeeds and produces
        # a localized compile context with InitSpriteTextFont resetting to System.
        real_check = subprocess.run(
            ["make", "-f", "cjk_fonts.mk", "cjk-fonts-check"],
            cwd=ROOT,
            env=env_grado,
            capture_output=True,
            text=True,
            timeout=240,
        )
        self.assertEqual(real_check.returncode, 0, real_check.stdout + real_check.stderr)
        ctx_path = (
            ROOT
            / "build/expansion-modern-locale-en-ja-zh-hans/release/aapcs/selected-text-inputs.json"
        )
        ctx_doc = json.loads(ctx_path.read_text(encoding="utf-8"))
        fontgrp_unit = next(
            u for u in ctx_doc["units"] if u["logical_source"] == "src/fontgrp.c"
        )
        mask_vals = [
            int(a.split("=", 1)[1].rstrip("uUlL"), 0)
            for a in fontgrp_unit["compiler_argv"]
            if a.startswith("-DFE8_EXPANSION_ENABLED_LOCALE_MASK=")
        ]
        self.assertEqual(mask_vals, [0x7], fontgrp_unit["compiler_argv"])
        fontgrp_obs = json.loads(
            (ctx_path.parent / "src/fontgrp.textobs.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            fontgrp_obs.get("font_initializer_behaviors", {}).get("InitSpriteTextFont"),
            "system",
        )

        # 2. Prove why localized observation matters for CJK glyph atlases: a consumer calling
        #    SetTextFontGlyphs(1); InitSpriteTextFont(...); InitSpriteText(...); Text_DrawString(...)
        #    places its glyph in the System atlas under FE8_LOCALIZED_FONT_ENABLED=1, whereas
        #    English-only observation assigns it to Talk-only and omits it from System!
        from scripts.fonttools.cjk.inventory import collect_inventory
        from scripts.localization.game_catalog.tests.test_renderer_qualification import (
            _write_minimal_fixture,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )

        self.SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".loc_sprite_inv_", dir=self.SCRATCH) as tmp:
            work = Path(tmp)
            fix = _write_minimal_fixture(
                work / "fix",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "Sprite[X]")],
                ja_texts=["あ", "鶴"],
            )
            fix["zh_indexed"].write_text("#0x0000\n啊\n#0x0001\n鹤\n", encoding="utf-8")
            font_src = work / "fontgrp_stub.c"
            font_src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "void InitSpriteTextFont(struct Font *font, void *vramDest, int c) {\n"
                "    (void)vramDest; (void)c;\n"
                "    SetTextFont(font);\n"
                "#ifdef FE8_LOCALIZED_FONT_ENABLED\n"
                "    SetTextFontGlyphs(TEXT_GLYPHS_SYSTEM);\n"
                "#endif\n"
                "}\n",
                encoding="ascii",
            )
            caller_src = work / "sprite_box.c"
            caller_src.write_text(
                '#include "global.h"\n#include "fontgrp.h"\n'
                "static struct Font sFont;\n"
                "void DrawSpriteAfterTalk(void) {\n"
                "    struct Text th;\n"
                "    InitText(&th, 2);\n"
                "    SetTextFont(&sFont);\n"
                "    SetTextFontGlyphs(1);\n"
                "    InitSpriteTextFont(&sFont, (void *)0x06010000, 0);\n"
                "    Text_DrawString(&th, GetStringFromIndex(1));\n"
                "    SetTextFont(0);\n"
                "}\n",
                encoding="ascii",
            )
            overrides = {
                "english_texts_path": fix["texts"],
                "english_definitions_path": fix["defs"],
                "ja_indexed_path": fix["ja_indexed"],
                "ja_raw_path": fix["ja_raw"],
                "zh_indexed_path": fix["zh_indexed"],
                "zh_raw_path": fix["zh_raw"],
                "mapping_path": fix["mapping"],
                "target_header_path": fix["header"],
                "authored_paths": {},
                "ja_raw_expected_repository": None,
                "ja_raw_expected_revision": None,
            }
            en_ctx = _write_context(
                work / "en_ctx.json",
                [
                    _unit_dict(
                        compiler, logical_source="src/fontgrp.c",
                        source_path=font_src, object_path=work / "f_en.o",
                        extra_flags=("-O0", "-g2", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x1u"),
                    ),
                    _unit_dict(
                        compiler, logical_source="src/sprite_box.c",
                        source_path=caller_src, object_path=work / "c_en.o",
                        extra_flags=("-O0", "-g2", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x1u"),
                    ),
                ],
            )
            loc_ctx = _write_context(
                work / "loc_ctx.json",
                [
                    _unit_dict(
                        compiler, logical_source="src/fontgrp.c",
                        source_path=font_src, object_path=work / "f_loc.o",
                        extra_flags=("-O0", "-g2", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x7u"),
                    ),
                    _unit_dict(
                        compiler, logical_source="src/sprite_box.c",
                        source_path=caller_src, object_path=work / "c_loc.o",
                        extra_flags=("-O0", "-g2", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x7u"),
                    ),
                ],
            )
            en_inv = collect_inventory(
                ROOT, compile_context_path=en_ctx, observations_dir=work / "obs_en",
                catalog_overrides=overrides,
            )
            loc_inv = collect_inventory(
                ROOT, compile_context_path=loc_ctx, observations_dir=work / "obs_loc",
                catalog_overrides=overrides,
            )
            # English-only misses System glyph '鶴'/'鹤'; localized profile includes it in System!
            self.assertNotIn(ord("鶴"), set(en_inv["locale_glyphs"]["ja"]["system"]))
            self.assertNotIn(ord("鹤"), set(en_inv["locale_glyphs"]["zh-Hans"]["system"]))
            self.assertIn(ord("鶴"), set(loc_inv["locale_glyphs"]["ja"]["system"]))
            self.assertIn(ord("鹤"), set(loc_inv["locale_glyphs"]["zh-Hans"]["system"]))

    def test_compiled_tactician_grids_handle_escaped_literals_and_replacement_provider(self):
        """PR #531 Review 6370852425 (4945599297): inventory derives tactician grid glyphs
        from compiled ELF .rodata (including escaped literals and replacement providers)."""
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled CJK inventory observation")

        from scripts.fonttools.cjk.inventory import (
            _tactician_grid_strings,
            collect_inventory,
        )
        from scripts.localization.game_catalog.tests.test_renderer_qualification import (
            _write_minimal_fixture,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )

        self.SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".tact_grid_inv_", dir=self.SCRATCH) as tmp:
            work = Path(tmp)
            fix = _write_minimal_fixture(
                work / "fix",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "[Tact][X]")],
                ja_texts=["あ", "[CTRL:0080][CTRL:0020]"],
            )
            fix["zh_indexed"].write_text(
                "#0x0000\n啊\n#0x0001\n[CTRL:0080][CTRL:0020]\n", encoding="utf-8"
            )

            # Build 2 x 75-char grids per locale using escaped UCN + hex + octal literals
            # and replacement characters ('龍' U+9F8D for JA, '龙' U+9F99 for zh-Hans) absent
            # from the stock src/sio_tactician.c grids.
            ja_pad = "う" * 72
            zh_pad = "我" * 72
            repl_src = work / "repl_sio_tactician.c"
            repl_src.write_text(
                '#include "global.h"\n'
                '#include "sio.h"\n'
                "void StartTalkMsg(int x, int y, int msg);\n"
                f'static const char sTacticianGridJaHiragana[] = "\\u3042\\xE3\\x81\\x84\\u9F8D{ja_pad}";\n'
                f'static const char sTacticianGridJaKatakana[] = "\\343\\202\\242" "{"イ" * 74}";\n'
                f'static const char sTacticianGridZhHansFrequent[] = "\\u7684\\xE6\\x98\\xAF\\u9F99{zh_pad}";\n'
                f'static const char sTacticianGridZhHansExtended[] = "{"力" * 75}";\n'
                "const struct TacticianTextConf gTacticianTextConf[] = {\n"
                '    [0] = { .str = { "\\x41", "", "", "", "", "", "", "", "", "", "", "" } },\n'
                "};\n"
                "void CallTactTalk(void) { StartTalkMsg(0, 0, 1); }\n",
                encoding="utf-8",
            )
            ctx_path = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/sio_tactician.c",
                        source_path=repl_src,
                        object_path=work / "repl_sio_tactician.o",
                        extra_flags=("-O0", "-g2"),
                    )
                ],
            )
            overrides = {
                "english_texts_path": fix["texts"],
                "english_definitions_path": fix["defs"],
                "ja_indexed_path": fix["ja_indexed"],
                "ja_raw_path": fix["ja_raw"],
                "zh_indexed_path": fix["zh_indexed"],
                "zh_raw_path": fix["zh_raw"],
                "mapping_path": fix["mapping"],
                "target_header_path": fix["header"],
                "authored_paths": {},
                "ja_raw_expected_repository": None,
                "ja_raw_expected_revision": None,
            }
            inv = collect_inventory(
                ROOT,
                compile_context_path=ctx_path,
                observations_dir=work / "obs",
                catalog_overrides=overrides,
            )
            for style in ("system", "talk"):
                ja_set = set(inv["locale_glyphs"]["ja"][style])
                zh_set = set(inv["locale_glyphs"]["zh-Hans"][style])
                self.assertIn(ord("あ"), ja_set, style)
                self.assertIn(ord("い"), ja_set, style)
                self.assertIn(ord("ア"), ja_set, style)
                self.assertIn(ord("龍"), ja_set, style)
                self.assertIn(ord("龙"), zh_set, style)

            # Standalone source fallback also unescapes escaped literals to exact 75-char grids.
            fake_root = work / "fake_root"
            (fake_root / "src").mkdir(parents=True)
            shutil.copy2(repl_src, fake_root / "src/sio_tactician.c")
            ja_fb = _tactician_grid_strings(fake_root, "ja")
            self.assertEqual(len(ja_fb), 2)
            self.assertEqual(len(ja_fb[0][1]), 75)
            self.assertTrue(ja_fb[0][1].startswith("あい龍"))
            self.assertTrue(ja_fb[1][1].startswith("アイ"))

    def test_review_6373607771_inventory_observation_decoupled_from_final_atlas_outputs(self):
        """PR #531 Review 6373607771 finding 4947812874: removing owned final CJK atlas
        outputs must NOT block cjk-fonts-generate-inventory / expansion-modern-text-observations,
        while final build/qualification (without exclusion) still observes the real atlas unit."""
        compiler = shutil.which("arm-none-eabi-gcc")
        if compiler is None:
            self.skipTest("arm-none-eabi-gcc is required for compiled CJK inventory observation")

        from scripts.fonttools.cjk.inventory import build_generated_files, collect_inventory
        from scripts.localization.game_catalog.compiled_inputs import (
            CompiledInputError,
            RESOURCE_ONLY_FONT_ATLAS_LOGICAL_SOURCE,
            observe_all_units,
            validate_compiled_references,
        )
        from scripts.localization.game_catalog.tests.test_renderer_qualification import (
            _write_minimal_fixture,
        )
        from scripts.localization.game_catalog.tests.test_selected_admission import (
            _unit_dict,
            _write_context,
        )

        # 1. Dry-run Make plan for expansion-modern-text-observations (localized CJK profile)
        #    must NOT depend on localized_font_data.pre.c or any graphics/fonts/cjk/* atlas file,
        #    and must exclude src/data/localized_font_data.c via --exclude-logical-source.
        obs_plan = subprocess.run(
            [
                "make", "-f", "Makefile", "-n", "expansion-modern-text-observations",
                "FE8_PROJECT=default",
                "FE8_PROJECT_PROFILE=default",
                "MODERN_CONFIG=release",
                "MODERN_ABI=aapcs",
                "MODERN_BUILD_ROOT=build/expansion-modern-locale-en-ja-zh-hans",
                "MODERN_ROM_SIZE=32M",
                "EXPANSION_DEFAULT_LOCALE=en",
                "EXPANSION_PSEUDO_LOCALE=0",
                "EXPANSION_HQ_MIXER=0",
                "EXPANSION_ENABLED_LOCALES=en,ja,zh-Hans",
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        self.assertNotIn("localized_font_data.pre.c", obs_plan)
        self.assertNotIn("graphics/fonts/cjk/", obs_plan)
        self.assertIn("--exclude-logical-source src/data/localized_font_data.c", obs_plan)
        self.assertIn("selected-text-source-observations.stamp", obs_plan)

        # 2. Isolated regeneration with ALL owned final CJK atlas outputs DELETED and
        #    src/data/localized_font_data.c (with INCBIN_U8 + sizeof assertions) present in
        #    the compile context: source-only observe-all + generate-inventory MUST succeed
        #    and discover glyphs from scratch, whereas non-excluded observation fails closed!
        self.SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".missing_atlas_", dir=self.SCRATCH) as tmp:
            work = Path(tmp)
            root = work / "root"
            for relative in ("fonts/cjk", "src", "include", "texts", "assets"):
                shutil.copytree(
                    ROOT / relative,
                    root / relative,
                    ignore=shutil.ignore_patterns("*.o", "__pycache__"),
                )
            for git_args in (("init", "--quiet"), ("add", "--", "src", "include")):
                subprocess.run(["git", "-C", str(root), *git_args], check=True)
            # Owned final CJK atlas directory is completely absent!
            self.assertFalse((root / "graphics/fonts/cjk").exists())

            fix = _write_minimal_fixture(
                work / "fix",
                en_texts=[("MSG_000", "[X]"), ("MSG_001", "Atlas[X]")],
                ja_texts=["あ", "鶴"],
            )
            fix["zh_indexed"].write_text("#0x0000\n啊\n#0x0001\n鹤\n", encoding="utf-8")
            caller_src = work / "atlas_caller.c"
            caller_src.write_text(
                '#include "global.h"\n'
                "void StartTalkMsg(int x, int y, int msg);\n"
                "void UseTalk(void) { StartTalkMsg(0, 0, 1); }\n",
                encoding="ascii",
            )
            atlas_unit = _unit_dict(
                compiler,
                logical_source=RESOURCE_ONLY_FONT_ATLAS_LOGICAL_SOURCE,
                source_path=root / "src/data/localized_font_data.c",
                object_path=work / "localized_font_data.o",
                extra_flags=("-O0", "-g2", "-DMODERN=1", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x7u"),
            )
            atlas_unit["compiler_input"] = str(work / "localized_font_data.pre.c")
            atlas_unit["compiler_argv"][atlas_unit["compiler_argv"].index("-c") + 1] = atlas_unit["compiler_input"]
            atlas_unit["preprocessor_argv"] = [
                str(ROOT / "tools/preproc/preproc"),
                str(root / "src/data/localized_font_data.c"),
            ]
            ctx_path = _write_context(
                work / "ctx.json",
                [
                    _unit_dict(
                        compiler,
                        logical_source="src/atlas_caller.c",
                        source_path=caller_src,
                        object_path=work / "atlas_caller.o",
                        extra_flags=("-O0", "-g2", "-DMODERN=1", "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x7u"),
                    ),
                    atlas_unit,
                ],
            )
            obs_dir = work / "obs"
            stamp_path = work / "source-obs.stamp"
            dep_path = work / "source-obs.d"

            # Source-only observe-all excluding the resource-only atlas unit succeeds with no .pre.c and no atlas files.
            obs_summary = observe_all_units(
                ctx_path,
                observations_dir=obs_dir,
                stamp_path=stamp_path,
                depfile_path=dep_path,
                exclude_logical_sources=(RESOURCE_ONLY_FONT_ATLAS_LOGICAL_SOURCE,),
            )
            self.assertEqual(obs_summary["unit_count"], 1)
            self.assertTrue(stamp_path.is_file())

            # Negative control 1: full observation (final build / qualification path, without exclusion)
            # STILL rejects missing preprocessed localized_font_data.pre.c because of sizeof(INCBIN).
            with self.assertRaisesRegex(CompiledInputError, r"sizeof/alignof over stubbed INCBIN"):
                observe_all_units(ctx_path, observations_dir=work / "obs_full")
            with self.assertRaisesRegex(CompiledInputError, r"sizeof/alignof over stubbed INCBIN"):
                validate_compiled_references(
                    ctx_path, target_count=2, observations_dir=work / "obs_full"
                )

            # Negative control 2: arbitrary gameplay units cannot be excluded from observation.
            with self.assertRaisesRegex(CompiledInputError, r"only the resource-only font atlas unit"):
                observe_all_units(
                    ctx_path,
                    observations_dir=obs_dir,
                    exclude_logical_sources=("src/atlas_caller.c",),
                )

            # Inventory glyph discovery & full regeneration succeed completely without graphics/fonts/cjk/*.
            overrides = {
                "english_texts_path": fix["texts"],
                "english_definitions_path": fix["defs"],
                "ja_indexed_path": fix["ja_indexed"],
                "ja_raw_path": fix["ja_raw"],
                "zh_indexed_path": fix["zh_indexed"],
                "zh_raw_path": fix["zh_raw"],
                "mapping_path": fix["mapping"],
                "target_header_path": fix["header"],
                "authored_paths": {},
                "ja_raw_expected_repository": None,
                "ja_raw_expected_revision": None,
            }
            inv = collect_inventory(
                root,
                compile_context_path=ctx_path,
                observations_dir=obs_dir,
                catalog_overrides=overrides,
            )
            self.assertIn(ord("鶴"), set(inv["locale_glyphs"]["ja"]["talk"]))
            self.assertIn(ord("鹤"), set(inv["locale_glyphs"]["zh-Hans"]["talk"]))

            # Regenerate full real-catalog inventory files with graphics/fonts/cjk/ completely absent!
            real_ctx = (
                ROOT
                / "build/expansion-modern-locale-en-ja-zh-hans/release/aapcs/selected-text-inputs.json"
            )
            if not real_ctx.is_file():
                subprocess.run(
                    ["make", "-f", "cjk_fonts.mk", "cjk-fonts-prepare-observations"],
                    cwd=ROOT,
                    check=True,
                )
            gen_files = build_generated_files(root, compile_context_path=real_ctx)
            self.assertEqual(
                gen_files["fonts/cjk/corpora/ja.talk.txt"],
                (ROOT / "fonts/cjk/corpora/ja.talk.txt").read_bytes(),
            )
            self.assertEqual(
                gen_files["fonts/cjk/corpora/zh-Hans.talk.txt"],
                (ROOT / "fonts/cjk/corpora/zh-Hans.talk.txt").read_bytes(),
            )

    def test_compact_asset_check_rejects_misaligned_cjk_midline_dash(self):
        """Issue #602: check_compact_assets() rejects top-pinned U+2014/U+2015/U+2500 dashes."""
        from scripts.fonttools.cjk.package import _pack_engine_tile
        from scripts.fonttools.cjk.resource_index import encode_like_index

        def _tile_from_rows(row_patterns: dict[int, str]) -> bytes:
            indices = bytearray(256)
            for r, pat in row_patterns.items():
                for c, ch in enumerate(pat):
                    if ch != ".":
                        indices[r * 16 + c] = int(ch)
            return _pack_engine_tile(bytes(indices))

        bad_tiles = {
            "zh-Hans.talk": _tile_from_rows({1: "333333", 2: "333333"}),
            "zh-Hans.system": _tile_from_rows({2: ".333333", 3: "32222223", 4: ".333333"}),
        }
        self.SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".dash_gate_", dir=self.SCRATCH) as tmp:
            base = Path(tmp)
            for prefix, bad_tile in bad_tiles.items():
                with self.subTest(prefix=prefix):
                    root = base / prefix.replace(".", "_")
                    shutil.copytree(ROOT / "fonts/cjk", root / "fonts/cjk")
                    shutil.copytree(ROOT / "graphics/fonts/cjk", root / "graphics/fonts/cjk")
                    check_compact_assets(root)

                    cp_bytes = (root / f"graphics/fonts/cjk/{prefix}.codepoints.u32le").read_bytes()
                    cps = list(struct.unpack(f"<{len(cp_bytes) // 4}I", cp_bytes))
                    dash_idx = cps.index(0x2014)
                    bm_path = root / f"graphics/fonts/cjk/{prefix}.glyphs.2bpp"
                    raw_bm = bytearray(bm_path.read_bytes())
                    raw_bm[dash_idx * 64 : (dash_idx + 1) * 64] = bad_tile
                    bm_path.write_bytes(bytes(raw_bm))

                    lock_path = root / FEHRR_SOURCES
                    lock_doc = decode_index(lock_path.read_bytes())
                    for row in lock_doc["assets"][prefix]["glyphs"]:
                        if row["scalar"] == "U+2014":
                            row["packed_sha256"] = hashlib.sha256(bad_tile).hexdigest()
                    new_lock_bytes = encode_like_index(lock_doc, lock_path)
                    lock_path.write_bytes(new_lock_bytes)

                    mp = root / "graphics/fonts/cjk/manifest.json"
                    mdoc = json.loads(mp.read_text(encoding="utf-8"))
                    mdoc["assets"][prefix]["bitmap"]["sha256"] = hashlib.sha256(bytes(raw_bm)).hexdigest()
                    mdoc["sources"]["fehrr_priority"]["sha256"] = hashlib.sha256(new_lock_bytes).hexdigest()
                    mp.write_text(
                        json.dumps(mdoc, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8",
                    )

                    with self.assertRaisesRegex(
                        CjkFontError,
                        rf"{re.escape(prefix)}: dash glyph U\+2014 is vertically misaligned",
                    ):
                        check_compact_assets(root)


if __name__ == "__main__":
    unittest.main()
