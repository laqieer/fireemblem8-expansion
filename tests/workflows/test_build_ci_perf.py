"""Behavioral and fail-closed cache regressions for Build CI performance (#577)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from scripts import arm_compressing_linker as banim_linker
from scripts.localization.game_catalog import build as catalog_build
from scripts.localization.game_catalog import compiled_inputs
from scripts.localization.game_locales import width_contract
from scripts.modernize.tests.make_database import (
    make_database_rule,
    make_database_rule_header,
    make_database_variable,
)
from scripts.texttools.multilang_codec import codec


ROOT = Path(__file__).resolve().parents[2]


class ArmCompressingLinkerCacheTests(unittest.TestCase):
    def _make_inputs(self, directory: Path, count: int = 16) -> list[tuple[str, str, str | None]]:
        obj_list: list[tuple[str, str, str | None]] = []
        for idx in range(count):
            path = directory / f"sheet_{idx:02d}.4bpp.lz"
            path.write_bytes(bytes(((idx + k) & 0xFF for k in range(32))))
            obj_list.append((str(path), ".data", None))
        return obj_list

    def test_content_verified_cache_reuses_and_invalidates_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            fake_tmp = work / "tmp-root"
            fake_tmp.mkdir()
            ld_stub = work / "fake-ld"
            objcopy_stub = work / "fake-objcopy"
            ld_stub.write_text("#!/bin/sh\nexit 0\n", encoding="ascii")
            objcopy_stub.write_text("#!/bin/sh\nexit 0\n", encoding="ascii")
            ld_stub.chmod(0o755)
            objcopy_stub.chmod(0o755)

            inputs_dir = work / "inputs"
            inputs_dir.mkdir()
            obj_list = self._make_inputs(inputs_dir, count=banim_linker.MIN_CACHE_ENTRIES)

            with mock.patch.object(tempfile, "gettempdir", return_value=str(fake_tmp)):
                key = banim_linker.compute_packing_cache_key(
                    obj_list, 0x08C02000, str(ld_stub), str(objcopy_stub), ""
                )
                self.assertIsNotNone(key)

                out1 = work / "out1" / "data_banim.o"
                out1.parent.mkdir()
                expected_obj = b"ELF-PACKED-BANIM-PAYLOAD"
                expected_sym = b"ELF-PACKED-BANIM-SYMBOLS"
                out1.write_bytes(expected_obj)
                Path(f"{out1}.sym.o").write_bytes(expected_sym)
                old_ns = time.time_ns() - 10_000_000_000
                os.utime(out1, ns=(old_ns, old_ns))
                os.utime(f"{out1}.sym.o", ns=(old_ns, old_ns))

                banim_linker._store_cached_output(key, str(out1))

                # Same output path with older mtime advances mtime without rewriting bytes.
                self.assertTrue(
                    banim_linker._try_restore_or_touch_cached_output(key, str(out1))
                )
                self.assertEqual(out1.read_bytes(), expected_obj)
                self.assertEqual(Path(f"{out1}.sym.o").read_bytes(), expected_sym)
                self.assertGreater(out1.stat().st_mtime_ns, old_ns)

                # Distinct output directory publishes exact cached bytes atomically.
                out2 = work / "nested" / "out2" / "project_data_banim.o"
                self.assertFalse(out2.parent.exists())
                self.assertTrue(
                    banim_linker._try_restore_or_touch_cached_output(key, str(out2))
                )
                self.assertEqual(out2.read_bytes(), expected_obj)
                self.assertEqual(Path(f"{out2}.sym.o").read_bytes(), expected_sym)

                # Negative controls: base_addr, section/compression, 1-byte input edit, symlink.
                key_shifted = banim_linker.compute_packing_cache_key(
                    obj_list, 0x08C02004, str(ld_stub), str(objcopy_stub), ""
                )
                self.assertNotEqual(key_shifted, key)
                self.assertFalse(
                    banim_linker._try_restore_or_touch_cached_output(
                        key_shifted, str(work / "miss1.o")
                    )
                )

                sec_changed = [(obj_list[0][0], ".rodata", None), *obj_list[1:]]
                self.assertNotEqual(
                    banim_linker.compute_packing_cache_key(
                        sec_changed, 0x08C02000, str(ld_stub), str(objcopy_stub), ""
                    ),
                    key,
                )

                first_input = Path(obj_list[0][0])
                orig_bytes = first_input.read_bytes()
                first_input.write_bytes(bytes([orig_bytes[0] ^ 0xFF]) + orig_bytes[1:])
                key_mutated = banim_linker.compute_packing_cache_key(
                    obj_list, 0x08C02000, str(ld_stub), str(objcopy_stub), ""
                )
                self.assertNotEqual(key_mutated, key)
                first_input.write_bytes(orig_bytes)

                # Corrupted cached payload must fail SHA-256 verification instead of publishing.
                cache_dir = Path(banim_linker._ensure_private_temp_subdir("fe8-arm-linker-cache"))
                (cache_dir / f"{key}.o").write_bytes(b"CORRUPTED")
                out3 = work / "out3" / "data_banim.o"
                self.assertFalse(
                    banim_linker._try_restore_or_touch_cached_output(key, str(out3))
                )
                self.assertFalse(out3.exists())

                # Symlinked input is rejected from cache key computation.
                symlink_path = inputs_dir / "symlink_sheet.4bpp.lz"
                symlink_path.symlink_to(first_input)
                with_symlink = [(str(symlink_path), ".data", None), *obj_list[1:]]
                self.assertIsNone(
                    banim_linker.compute_packing_cache_key(
                        with_symlink, 0x08C02000, str(ld_stub), str(objcopy_stub), ""
                    )
                )

                # Compressed .o inputs embed symbol names derived from basename into .sym.o;
                # renaming a compressed .o with identical bytes must change the cache key.
                comp_a = inputs_dir / "alpha_motion.o"
                comp_b = inputs_dir / "bravo_motion.o"
                comp_a.write_bytes(b"SAME-OBJECT-BYTES")
                comp_b.write_bytes(b"SAME-OBJECT-BYTES")
                key_comp_a = banim_linker.compute_packing_cache_key(
                    [(str(comp_a), ".data.script", "fk"), *obj_list[1:]],
                    0x08C02000,
                    str(ld_stub),
                    str(objcopy_stub),
                    "",
                )
                key_comp_b = banim_linker.compute_packing_cache_key(
                    [(str(comp_b), ".data.script", "fk"), *obj_list[1:]],
                    0x08C02000,
                    str(ld_stub),
                    str(objcopy_stub),
                    "",
                )
                self.assertIsNotNone(key_comp_a)
                self.assertNotEqual(key_comp_a, key_comp_b)

                # Group/world-writable cache dir is rejected fail-closed (never trusted),
                # and pre-existing regular file at cache path also fails closed to None.
                cache_dir.chmod(0o777)
                self.assertIsNone(
                    banim_linker._ensure_private_temp_subdir(
                        "fe8-arm-linker-cache", create=False
                    )
                )
                self.assertIsNone(
                    banim_linker._ensure_private_temp_subdir(
                        "fe8-arm-linker-cache", create=True
                    )
                )
                cache_dir.chmod(0o700)
                self.assertEqual(
                    banim_linker._ensure_private_temp_subdir("fe8-arm-linker-cache"),
                    str(cache_dir),
                )

                # Mode-0600 FIFO at cache metadata/object path returns False immediately
                # without blocking in os.open().
                if hasattr(os, "mkfifo"):
                    fifo_meta = cache_dir / f"{key}.json"
                    if fifo_meta.exists():
                        fifo_meta.unlink()
                    os.mkfifo(fifo_meta, 0o600)
                    t_fifo = time.perf_counter()
                    self.assertFalse(
                        banim_linker._try_restore_or_touch_cached_output(
                            key, str(work / "fifo_miss.o")
                        )
                    )
                    self.assertLess(time.perf_counter() - t_fifo, 2.0)
                    fifo_meta.unlink()

                uid = os.getuid() if hasattr(os, "getuid") else 0
                blocked = fake_tmp / f"fe8-blocked-cache-{uid}"
                blocked.write_bytes(b"not-a-dir")
                self.assertIsNone(banim_linker._ensure_private_temp_subdir("fe8-blocked-cache"))

                # Tools > 64 KiB are hashed completely, so replacing tool contents while
                # preserving exact size and mtime still invalidates both tool identity helpers.
                big_tool = work / "large-tool"
                payload_v1 = b"A" * 70_000
                payload_v2 = b"A" * 69_999 + b"B"
                big_tool.write_bytes(payload_v1)
                fixed_ns = 1_700_000_000_000_000_000
                os.utime(big_tool, ns=(fixed_ns, fixed_ns))
                key_big_v1 = banim_linker.compute_packing_cache_key(
                    obj_list, 0x08C02000, str(big_tool), str(objcopy_stub), ""
                )
                exec_v1 = compiled_inputs._executable_identity(str(big_tool), source_root=ROOT)
                big_tool.write_bytes(payload_v2)
                os.utime(big_tool, ns=(fixed_ns, fixed_ns))
                key_big_v2 = banim_linker.compute_packing_cache_key(
                    obj_list, 0x08C02000, str(big_tool), str(objcopy_stub), ""
                )
                exec_v2 = compiled_inputs._executable_identity(str(big_tool), source_root=ROOT)
                self.assertIsNotNone(key_big_v1)
                self.assertNotEqual(key_big_v1, key_big_v2)
                self.assertNotEqual(exec_v1, exec_v2)


class Step2AndAdmissionCacheTests(unittest.TestCase):
    def test_linemarker_normalization_matches_across_build_roots_and_preserves_code(self):
        def make_unit(root_name: str) -> compiled_inputs.CompileUnit:
            return {
                "logical_source": "src/uiconfig.c",
                "selected_source": "src/uiconfig.c",
                "compiler_input": f"build/{root_name}/debug/aapcs/src/uiconfig.pre.c",
                "object": f"build/{root_name}/debug/aapcs/src/uiconfig.o",
                "compiler_argv": [
                    "arm-none-eabi-gcc",
                    "-Iinclude",
                    f"-Ibuild/{root_name}/expansion-localization/debug/generated",
                    f"-Ibuild/{root_name}/generated/assets/profile",
                    "-c",
                    f"build/{root_name}/debug/aapcs/src/uiconfig.pre.c",
                    "-o",
                    f"build/{root_name}/debug/aapcs/src/uiconfig.o",
                ],
                "preprocessor_argv": [],
            }

        stream_a = (
            b'# 1 "build/root-a/debug/aapcs/src/uiconfig.pre.c"\n'
            b'# 1 "include/global.h" 1\n'
            b'# 12 "build/root-a/expansion-localization/debug/generated/expansion_msg_ids.h" 1\n'
            b'enum { ID_TEST = 42 };\n'
            b'const char *sLiteral = "build/root-a/expansion-localization/debug/generated/x";\n'
        )
        stream_b = (
            b'# 1 "build/root-b/debug/aapcs/src/uiconfig.pre.c"\n'
            b'# 1 "include/global.h" 1\n'
            b'# 12 "build/root-b/expansion-localization/debug/generated/expansion_msg_ids.h" 1\n'
            b'enum { ID_TEST = 42 };\n'
            b'const char *sLiteral = "build/root-a/expansion-localization/debug/generated/x";\n'
        )
        norm_a = compiled_inputs._normalize_preprocessed_for_step2_cache(
            stream_a, unit=make_unit("root-a"), source_root=ROOT
        )
        norm_b = compiled_inputs._normalize_preprocessed_for_step2_cache(
            stream_b, unit=make_unit("root-b"), source_root=ROOT
        )
        self.assertEqual(norm_a, norm_b)
        # C string literals containing build paths are never rewritten.
        self.assertIn(
            b'"build/root-a/expansion-localization/debug/generated/x"', norm_b
        )

        # Changing line number, header basename, or C token must change normalized bytes.
        changed_line = stream_b.replace(b"# 12 ", b"# 13 ", 1)
        self.assertNotEqual(
            compiled_inputs._normalize_preprocessed_for_step2_cache(
                changed_line, unit=make_unit("root-b"), source_root=ROOT
            ),
            norm_a,
        )
        changed_token = stream_b.replace(b"42", b"43", 1)
        self.assertNotEqual(
            compiled_inputs._normalize_preprocessed_for_step2_cache(
                changed_token, unit=make_unit("root-b"), source_root=ROOT
            ),
            norm_a,
        )

        # INCBIN-stubbed symbols are distinguished from literal {0} initializers.
        fake_cc = ROOT / "scripts" / "check_docs.py"
        step2_key_plain = compiled_inputs._compute_step2_cache_key(
            raw_preprocessed_bytes=norm_a,
            step2_cmd=[str(fake_cc), "-c", "/tmp/u.i", "-o", "/tmp/u.o"],
            pre_path=Path("/tmp/u.i"),
            obj_path=Path("/tmp/u.o"),
            dump_path=Path("/tmp/u.orig"),
            readelf=str(fake_cc),
            logical_source="src/uiconfig.c",
            source_root=ROOT,
            char_sign_flags=[],
            incbin_stubbed_symbols=(),
        )
        step2_key_incbin = compiled_inputs._compute_step2_cache_key(
            raw_preprocessed_bytes=norm_a,
            step2_cmd=[str(fake_cc), "-c", "/tmp/u.i", "-o", "/tmp/u.o"],
            pre_path=Path("/tmp/u.i"),
            obj_path=Path("/tmp/u.o"),
            dump_path=Path("/tmp/u.orig"),
            readelf=str(fake_cc),
            logical_source="src/uiconfig.c",
            source_root=ROOT,
            char_sign_flags=[],
            incbin_stubbed_symbols=("gStubbedTable",),
        )
        self.assertIsNotNone(step2_key_plain)
        self.assertNotEqual(step2_key_plain, step2_key_incbin)

    def test_admit_english_cache_rebinds_font_inputs_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / "cache"
            report = {
                "schema_version": 2,
                "kind": "fe8u-english-text-admission",
                "target_count": 3414,
                "fixed_width_labels": {
                    "font_inputs": {
                        "en": {
                            "locale": "en",
                            "style": "system",
                            "native": {
                                "compiler_context": "build/r1/debug/aapcs/selected-text-inputs.json",
                                "source_root": str(ROOT),
                                "renderer_object": "build/r1/debug/aapcs/src/fontgrp.o",
                                "font_objects": [
                                    "build/r1/debug/aapcs/src/fontgrp-data.o",
                                    "build/r1/debug/aapcs/src/data/localized_font_data.o",
                                ],
                                "locale_mask": 1,
                            },
                        }
                    }
                },
            }
            key = hashlib.sha256(b"test-admit-key").hexdigest()
            catalog_build._store_admit_english_cache(cache_dir, key, report)

            r2_metrics = {
                "ascii": {"system": {65: 6}},
                "localized": {},
                "inputs": {
                    "compiler_context": "build/r2/debug/aapcs/selected-text-inputs.json",
                    "source_root": str(ROOT),
                    "renderer_object": "build/r2/debug/aapcs/src/fontgrp.o",
                    "font_objects": (
                        "build/r2/debug/aapcs/src/fontgrp-data.o",
                        "build/r2/debug/aapcs/src/data/localized_font_data.o",
                    ),
                    "locale_mask": 1,
                },
            }
            loaded = catalog_build._load_admit_english_cache(
                cache_dir, key, font_metrics=r2_metrics
            )
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(
                loaded["fixed_width_labels"]["font_inputs"]["en"]["native"]["compiler_context"],
                "build/r2/debug/aapcs/selected-text-inputs.json",
            )
            self.assertEqual(
                loaded["fixed_width_labels"]["font_inputs"]["en"]["native"]["font_objects"],
                [
                    "build/r2/debug/aapcs/src/fontgrp-data.o",
                    "build/r2/debug/aapcs/src/data/localized_font_data.o",
                ],
            )

            # Tampering with stored report invalidates SHA-256 guard.
            shard_file = cache_dir / "admit-english" / key[:2] / f"{key}.json"
            self.assertEqual(cache_dir.stat().st_mode & 0o777, 0o700)
            self.assertEqual((cache_dir / "admit-english").stat().st_mode & 0o777, 0o700)
            self.assertEqual(shard_file.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(shard_file.stat().st_mode & 0o777, 0o600)
            doc = json.loads(shard_file.read_text(encoding="utf-8"))
            doc["report"]["target_count"] = 9999
            shard_file.write_text(json.dumps(doc), encoding="utf-8")
            self.assertIsNone(
                catalog_build._load_admit_english_cache(cache_dir, key, font_metrics=r2_metrics)
            )

            # Escaped lone surrogates in corrupted JSON are treated as cache misses
            # rather than raising UnicodeEncodeError during canonical serialization.
            shard_file.write_text(
                '{"cache_key": "' + key + '", "report_sha256": "deadbeef", '
                '"report": {"kind": "\\ud800"}}\n',
                encoding="utf-8",
            )
            shard_file.chmod(0o600)
            self.assertIsNone(
                catalog_build._load_admit_english_cache(cache_dir, key, font_metrics=r2_metrics)
            )
            step2_shard = cache_dir / key[:2]
            step2_shard.mkdir(mode=0o700, exist_ok=True)
            step2_file = step2_shard / f"{key}.json"
            fake_step2_keys = {k: [] for k in compiled_inputs._STEP2_OBSERVATION_KEYS}
            for fname, ftype in compiled_inputs._STEP2_OBSERVATION_KEY_TYPES.items():
                fake_step2_keys[fname] = {} if ftype is dict else ([] if ftype is list else 0)
            fake_step2_keys["direct_calls"] = [{"bad": "\\ud800"}]
            raw_surrogate = (
                '{"cache_key": "' + key + '", '
                f'"schema_version": {compiled_inputs.OBSERVATION_SCHEMA_VERSION}, '
                '"step2_sha256": "deadbeef", "step2": '
                + json.dumps(fake_step2_keys).replace("\\\\ud800", "\\ud800")
                + "}\n"
            )
            step2_file.write_text(raw_surrogate, encoding="utf-8")
            step2_file.chmod(0o600)
            self.assertIsNone(compiled_inputs._load_step2_cache(cache_dir, key))

            # Symlinked cache entries and group/world-writable cache dirs fail closed.
            catalog_build._store_admit_english_cache(cache_dir, key, report)
            self.assertIsNotNone(
                catalog_build._load_admit_english_cache(cache_dir, key, font_metrics=r2_metrics)
            )
            cache_dir.chmod(0o777)
            self.assertIsNone(
                catalog_build._load_admit_english_cache(cache_dir, key, font_metrics=r2_metrics)
            )
            cache_dir.chmod(0o700)
            outside = Path(tmp) / "outside.json"
            outside.write_bytes(shard_file.read_bytes())
            outside.chmod(0o600)
            shard_file.unlink()
            shard_file.symlink_to(outside)
            self.assertIsNone(
                catalog_build._load_admit_english_cache(cache_dir, key, font_metrics=r2_metrics)
            )
            shard_file.unlink()

            # Mode-0600 FIFO entries return None immediately without hanging os.open().
            if hasattr(os, "mkfifo"):
                os.mkfifo(shard_file, 0o600)
                if step2_file.exists():
                    step2_file.unlink()
                os.mkfifo(step2_file, 0o600)
                t_fifo = time.perf_counter()
                self.assertIsNone(
                    catalog_build._load_admit_english_cache(
                        cache_dir, key, font_metrics=r2_metrics
                    )
                )
                self.assertIsNone(compiled_inputs._load_step2_cache(cache_dir, key))
                self.assertLess(time.perf_counter() - t_fifo, 2.0)
                shard_file.unlink()
                step2_file.unlink()

            # Transitive #include text edits invalidate _compute_admit_english_cache_key.
            txt_dir = Path(tmp) / "texts"
            txt_dir.mkdir()
            child_txt = txt_dir / "child.txt"
            root_txt = txt_dir / "root.txt"
            defs_txt = txt_dir / "defs.txt"
            hdr = txt_dir / "msg.h"
            aliases = txt_dir / "aliases.json"
            reg = txt_dir / "registry.json"
            pmap = txt_dir / "pmap.json"
            proot = Path(tmp) / "portraits"
            (proot / "assets").mkdir(parents=True)
            preg = proot / "assets" / "portrait_registry.json"
            ev_dir = Path(tmp) / "events"
            ev_dir.mkdir()
            (ev_dir / "ev.h").write_text("/* ev1 */\n", encoding="utf-8")

            child_txt.write_text("#0x0001\nHello[X]\n", encoding="utf-8")
            root_txt.write_text('#include "child.txt"\n', encoding="utf-8")
            defs_txt.write_text("[X] = 0\n", encoding="utf-8")
            hdr.write_text("#define MSG_COUNT 2\n", encoding="utf-8")
            for p in (aliases, reg, pmap, preg):
                p.write_text("{}\n", encoding="utf-8")

            common_kwargs = dict(
                repo_root=Path(tmp),
                english_texts_path=root_txt,
                english_definitions_path=defs_txt,
                target_header_path=hdr,
                fixed_width_aliases_path=aliases,
                width_registry_path=reg,
                portrait_map_path=pmap,
                portrait_root_path=proot,
                event_root_path=ev_dir,
                font_metrics=None,
                max_storage_bytes=64,
                observations=(),
            )
            admit_k1 = catalog_build._compute_admit_english_cache_key(**common_kwargs)
            self.assertIsNotNone(admit_k1)
            # Edit included child file with identical byte length.
            child_txt.write_text("#0x0001\nWorld[X]\n", encoding="utf-8")
            admit_k2 = catalog_build._compute_admit_english_cache_key(**common_kwargs)
            self.assertIsNotNone(admit_k2)
            self.assertNotEqual(admit_k1, admit_k2)

            # Transitive Python dependencies (e.g. legacy_spacing.py and
            # structural_completion.py) participate in _admit_sources_digest.
            fake_scripts = Path(tmp) / "fake_scripts"
            (fake_scripts / "localization" / "game_locales").mkdir(parents=True)
            (fake_scripts / "generated_data").mkdir()
            (fake_scripts / "texttools").mkdir()
            leg = fake_scripts / "localization" / "legacy_spacing.py"
            stc = fake_scripts / "localization" / "game_locales" / "structural_completion.py"
            leg.write_text("SPACE = 1\n", encoding="utf-8")
            stc.write_text("MASK = 1\n", encoding="utf-8")
            d0 = catalog_build._admit_sources_digest(fake_scripts)
            leg.write_text("SPACE = 2\n", encoding="utf-8")
            d1 = catalog_build._admit_sources_digest(fake_scripts)
            stc.write_text("MASK = 2\n", encoding="utf-8")
            d2 = catalog_build._admit_sources_digest(fake_scripts)
            self.assertNotEqual(d0, d1)
            self.assertNotEqual(d1, d2)

    def test_width_contract_source_cache_invalidates_when_c_source_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "src").mkdir()
            (repo / "include" / "constants").mkdir(parents=True)
            (repo / "include" / "constants" / "msg.h").write_text(
                "#define MSG_A 0x0010\n#define MSG_B 0x0020\n", encoding="utf-8"
            )
            c_file = repo / "src" / "sample.c"
            c_file.write_text("void f(void) { PutSioText(MSG_A, 0); }\n", encoding="utf-8")

            first = width_contract._direct_system_target_ids(repo, 0x0100)
            self.assertEqual(set(first), {0x0010})
            with self.assertRaises(TypeError):
                first[0x0099] = "mutated"  # type: ignore[index]

            # Mutating returned _msg_macro_values copy must not poison cached macros.
            macros = width_contract._msg_macro_values(repo)
            macros["MSG_A"] = 0x0099
            self.assertEqual(width_contract._msg_macro_values(repo)["MSG_A"], 0x0010)

            # Same-byte-length in-place edit (no size delta, same coarse mtime window)
            # must still invalidate the content-keyed source cache.
            same_mtime = c_file.stat().st_mtime_ns
            c_file.write_text("void f(void) { PutSioText(MSG_B, 0); }\n", encoding="utf-8")
            os.utime(c_file, ns=(same_mtime, same_mtime))
            second = width_contract._direct_system_target_ids(repo, 0x0100)
            self.assertEqual(set(second), {0x0020})


class MultilangCodecFastPathEquivalenceTests(unittest.TestCase):
    def test_fast_root_table_matches_reference_decoder_across_deep_and_error_cases(self):
        # Skewed distribution forcing Huffman depths > 8 bits alongside short codes.
        messages: list[bytes] = []
        for idx in range(20):
            freq = 1 << max(0, 12 - idx)
            payload = bytes([0x20 + idx, 0x41 + (idx % 26)]) * 2 + b"\x00"
            messages.extend([payload] * freq)
        messages.append(b"\x80\x00\x01\x00")
        catalog = codec.build_catalog(messages, suffix_share=True, bit_framed=True)
        assert catalog.model is not None
        tuple_nodes = catalog.model.nodes
        list_nodes = list(tuple_nodes)  # list bypasses _build_fast_root_table

        max_depth = max(c.bit_length for c in catalog.model.codes)
        self.assertGreater(max_depth, 8)

        for entry in set(catalog.entries):
            if not entry.present or entry.pointer_offset is None:
                continue
            blob = catalog.compressed_blob[
                entry.pointer_offset : entry.pointer_offset + entry.compressed_size
            ]
            for cap in (entry.decoded_size, max(0, entry.decoded_size - 1), 1, 0):
                for framed in (True, False):
                    fast = codec.decompress_bounded(
                        tuple_nodes,
                        len(tuple_nodes),
                        catalog.model.root_index,
                        blob,
                        len(blob),
                        entry.bit_length,
                        cap,
                        bit_framed=framed,
                    )
                    slow = codec.decompress_bounded(
                        list_nodes,
                        len(list_nodes),
                        catalog.model.root_index,
                        blob,
                        len(blob),
                        entry.bit_length,
                        cap,
                        bit_framed=framed,
                    )
                    self.assertEqual(fast, slow)

            # Truncated bit-lengths at every boundary must match slow decoder identically.
            for trunc_bits in range(0, min(entry.bit_length, 24)):
                fast_t = codec.decompress_bounded(
                    tuple_nodes,
                    len(tuple_nodes),
                    catalog.model.root_index,
                    blob,
                    len(blob),
                    trunc_bits,
                    entry.decoded_size + 4,
                    bit_framed=True,
                )
                slow_t = codec.decompress_bounded(
                    list_nodes,
                    len(list_nodes),
                    catalog.model.root_index,
                    blob,
                    len(blob),
                    trunc_bits,
                    entry.decoded_size + 4,
                    bit_framed=True,
                )
                self.assertEqual(fast_t, slow_t)


class ModernMakePerfWiringTests(unittest.TestCase):
    def _make_db(self, *args: str) -> str:
        proc = subprocess.run(
            ["make", "--no-print-directory", "-rR", "-n", "-p", *args, "__issue577_probe__"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertNotEqual(proc.returncode, 0)
        return proc.stdout

    def test_dry_run_and_custom_compiler_suppress_ccache_launcher(self):
        # 1. Explicit launcher activates on normal dry-run=empty simulation? Under -n,
        # MODERN_DRY_RUN is non-empty ("n"), so even an explicit launcher is suppressed!
        dry_recipe = subprocess.run(
            [
                "make",
                "--no-print-directory",
                "-n",
                "NODEP=1",
                "MODERN_CONFIG=debug",
                "MODERN_ABI=aapcs",
                "MODERN_CC_LAUNCHER=/custom/ccache-sentinel",
                "-o",
                "expansion-modern-toolchain-check",
                "-o",
                "build/expansion-modern/expansion-localization/debug/generated/expansion_msg_ids.h",
                "-o",
                "build/expansion-modern/debug/aapcs/generated/compile_settings.txt",
                "build/expansion-modern/debug/aapcs/src/main.o",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        self.assertNotIn("ccache-sentinel", dry_recipe.stdout)
        self.assertNotIn("CCACHE_NOHASHDIR=1", dry_recipe.stdout)

        # 2. Custom MODERN_CC wrapper evaluates MODERN_CC_LAUNCHER to empty even when
        # MODERN_DETECTED_CCACHE is present and MODERN_DRY_RUN is cleared.
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            probe_mk = work / "probe.mk"
            build_root = work / "build-root"
            probe_mk.write_text(
                "include Makefile\n"
                ".PHONY: print-cc-launcher\n"
                "print-cc-launcher:\n"
                '\t@printf "LAUNCHER=%s\\n" "$(MODERN_CC_LAUNCHER)"\n',
                encoding="ascii",
            )

            def eval_launcher(*extra: str) -> str:
                out = subprocess.run(
                    [
                        "make",
                        "--no-print-directory",
                        "-s",
                        "-f",
                        str(probe_mk),
                        f"MODERN_BUILD_ROOT={build_root}",
                        "NODEP=1",
                        "MODERN_DETECTED_CCACHE=/usr/bin/ccache",
                        "MODERN_DEFAULT_CC_PATH=/usr/bin/arm-none-eabi-gcc",
                        *extra,
                        "print-cc-launcher",
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=60,
                )
                lines = [
                    line[len("LAUNCHER=") :]
                    for line in out.stdout.splitlines()
                    if line.startswith("LAUNCHER=")
                ]
                self.assertEqual(len(lines), 1, out.stdout)
                return lines[0]

            self.assertEqual(eval_launcher("MODERN_DRY_RUN="), "/usr/bin/ccache")
            self.assertEqual(
                eval_launcher(
                    "MODERN_CC=/usr/bin/arm-none-eabi-gcc",
                    "MODERN_DRY_RUN=",
                ),
                "/usr/bin/ccache",
            )
            self.assertEqual(
                eval_launcher(
                    "MODERN_CC=/tmp/custom-arm-gcc-wrapper",
                    "MODERN_DRY_RUN=",
                ),
                "",
            )
            self.assertEqual(eval_launcher("MODERN_DRY_RUN=1"), "")

            # Real compile recipe passes direct-mode sloppiness and CCACHE_COMPILERCHECK=content.
            real_recipe = subprocess.run(
                [
                    "make",
                    "--no-print-directory",
                    "-n",
                    f"MODERN_BUILD_ROOT={build_root}",
                    "NODEP=1",
                    "MODERN_CC_LAUNCHER=/usr/bin/ccache",
                    "MODERN_DRY_RUN=",
                    f"{build_root}/debug/aapcs/src/main.o",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
                timeout=60,
            )
            self.assertIn("CCACHE_COMPILERCHECK=content", real_recipe.stdout)
            self.assertIn("CCACHE_NOCPP2=1", real_recipe.stdout)
            self.assertIn(
                "CCACHE_SLOPPINESS=include_file_mtime,include_file_ctime",
                real_recipe.stdout,
            )
            self.assertIn(" -Og -g ", real_recipe.stdout)
            self.assertNotIn("-g3", real_recipe.stdout)

    def test_release_linker_check_omits_debug_only_phase_control_profile_rom(self):
        debug_db = self._make_db("MODERN_CONFIG=debug", "MODERN_ABI=aapcs")
        debug_header = make_database_rule_header(debug_db, "expansion-modern-linker-check")
        self.assertIsNotNone(debug_header)
        assert debug_header is not None
        self.assertIn("expansion-modern-debugtools-phase-control-check", debug_header)
        self.assertNotIn("expansion-modern-debugtools-phase-control-profile-rom", debug_header)
        for shard_idx in range(1, 5):
            self.assertIn(
                f"expansion-modern-native-project-shard-{shard_idx}-check",
                debug_header,
            )

        release_db = self._make_db("MODERN_CONFIG=release", "MODERN_ABI=aapcs")
        release_header = make_database_rule_header(release_db, "expansion-modern-linker-check")
        self.assertIsNotNone(release_header)
        assert release_header is not None
        self.assertIn("expansion-modern-debugtools-phase-control-check", release_header)
        self.assertNotIn("expansion-modern-debugtools-phase-control-profile-rom", release_header)
        for shard_idx in range(1, 5):
            self.assertNotIn(
                f"expansion-modern-native-project-shard-{shard_idx}-check",
                release_header,
            )

        # Exact 27-target bijection across the 4 parallel debug shards + linker-check recipe.
        collected: list[str] = []
        for target_name in (
            "expansion-modern-native-project-shard-1-check",
            "expansion-modern-native-project-shard-2-check",
            "expansion-modern-native-project-shard-3-check",
            "expansion-modern-native-project-shard-4-check",
            "expansion-modern-linker-check",
        ):
            rule = make_database_rule(debug_db, target_name)
            self.assertIsNotNone(rule)
            assert rule is not None
            for line in rule.replace("\\\n", " ").splitlines():
                if not line.startswith("\t") or " -m unittest " not in line:
                    continue
                if " discover " in line:
                    continue
                after = line.split(" -m unittest ", 1)[1].split()
                collected.extend(tok for tok in after if not tok.startswith("-"))
        self.assertEqual(len(collected), 27)
        self.assertEqual(len(set(collected)), 27)

    def test_orthogonal_profile_rom_bundles_and_warmup_gate(self):
        debug_db = self._make_db("MODERN_CONFIG=debug", "MODERN_ABI=aapcs")
        release_db = self._make_db("MODERN_CONFIG=release", "MODERN_ABI=aapcs")

        # 1. Flashcart uses the orthogonal bundle ROM for enabled and reuses
        #    expansion-modern-rom for un-overridden disabled controls.
        #    Unit Stat Debug Menu reuses expansion-modern-rom as its enabled ROM
        #    in unified MODERN_CONFIG=debug (default 1) and as its disabled ROM
        #    in MODERN_CONFIG=release (default 0, sharing the bundle ROM for enabled).
        for cfg, db in (("debug", debug_db), ("release", release_db)):
            with self.subTest(config=cfg):
                fc_header = make_database_rule_header(db, "expansion-modern-flashcart-check")
                us_header = make_database_rule_header(
                    db, "expansion-modern-unit-stat-debug-menu-check"
                )
                self.assertIsNotNone(fc_header)
                self.assertIsNotNone(us_header)
                assert fc_header is not None and us_header is not None
                self.assertIn("expansion-modern-flashcart-unit-stat-bundle-rom", fc_header)
                self.assertIn("expansion-modern-rom", fc_header)
                self.assertNotIn("expansion-modern-flashcart-disabled-rom", fc_header)
                self.assertIn("expansion-modern-rom", us_header)
                if cfg == "debug":
                    self.assertIn("expansion-modern-unit-stat-debug-menu-disabled-rom", us_header)
                    self.assertNotIn("expansion-modern-unit-stat-debug-menu-enabled-rom", us_header)
                else:
                    self.assertIn("expansion-modern-flashcart-unit-stat-bundle-rom", us_header)
                    self.assertNotIn("expansion-modern-unit-stat-debug-menu-disabled-rom", us_header)

                bundle_rule = make_database_rule(
                    db, "expansion-modern-flashcart-unit-stat-bundle-rom"
                )
                self.assertIsNotNone(bundle_rule)
                assert bundle_rule is not None
                self.assertIn("EXPANSION_EZFLASH_OMEGA=1", bundle_rule)
                self.assertIn("EXPANSION_UNIT_STAT_DEBUG_MENU=1", bundle_rule)

        # Negative control: explicit flashcart or unit-stat overrides fall back to
        # dedicated isolated disabled-profile ROMs instead of reusing expansion-modern-rom.
        override_db = self._make_db(
            "MODERN_CONFIG=debug",
            "MODERN_ABI=aapcs",
            "EXPANSION_EZFLASH_OMEGA=1",
            "EXPANSION_UNIT_STAT_DEBUG_MENU=1",
        )
        fc_override_header = make_database_rule_header(
            override_db, "expansion-modern-flashcart-check"
        )
        us_override_header = make_database_rule_header(
            override_db, "expansion-modern-unit-stat-debug-menu-check"
        )
        assert fc_override_header is not None and us_override_header is not None
        self.assertIn("expansion-modern-flashcart-disabled-rom", fc_override_header)
        self.assertIn("expansion-modern-unit-stat-debug-menu-disabled-rom", us_override_header)
        self.assertIn("expansion-modern-unit-stat-debug-menu-enabled-rom", us_override_header)
        self.assertNotIn("expansion-modern-flashcart-unit-stat-bundle-rom", us_override_header)

        # Custom FE8_PROJECT or explicit F-prefixed game code keeps unit-stat-debug-menu-check
        # decoupled from FLASHCART_SAFE_HEADER rejections (debug reuses its own
        # unified expansion-modern-rom; release builds unit-stat-debug-menu-enabled-rom).
        project_debug_db = self._make_db(
            "MODERN_DRY_RUN=1",
            "MODERN_CONFIG=debug",
            "MODERN_ABI=aapcs",
            "FE8_PROJECT=restoration-of-grado",
            "FE8_PROJECT_PROFILE=primary",
            "EXPANSION_ROM_GAME_CODE=FE8X",
        )
        us_project_debug_header = make_database_rule_header(
            project_debug_db, "expansion-modern-unit-stat-debug-menu-check"
        )
        assert us_project_debug_header is not None
        self.assertIn("expansion-modern-rom", us_project_debug_header)
        self.assertIn("expansion-modern-unit-stat-debug-menu-disabled-rom", us_project_debug_header)
        self.assertNotIn("expansion-modern-flashcart-unit-stat-bundle-rom", us_project_debug_header)

        project_release_db = self._make_db(
            "MODERN_DRY_RUN=1",
            "MODERN_CONFIG=release",
            "MODERN_ABI=aapcs",
            "FE8_PROJECT=restoration-of-grado",
            "FE8_PROJECT_PROFILE=primary",
            "EXPANSION_ROM_GAME_CODE=FE8X",
        )
        us_project_release_header = make_database_rule_header(
            project_release_db, "expansion-modern-unit-stat-debug-menu-check"
        )
        assert us_project_release_header is not None
        self.assertIn("expansion-modern-unit-stat-debug-menu-enabled-rom", us_project_release_header)
        self.assertNotIn("expansion-modern-flashcart-unit-stat-bundle-rom", us_project_release_header)

        # 2. Debug phase-control reuses blue-phase-delegate-profile-rom; release uses default ROM.
        pc_debug_header = make_database_rule_header(
            debug_db, "expansion-modern-debugtools-phase-control-check"
        )
        pc_release_header = make_database_rule_header(
            release_db, "expansion-modern-debugtools-phase-control-check"
        )
        assert pc_debug_header is not None and pc_release_header is not None
        self.assertIn("expansion-modern-blue-phase-delegate-profile-rom", pc_debug_header)
        self.assertNotIn("expansion-modern-debugtools-phase-control-profile-rom", pc_debug_header)
        self.assertIn("expansion-modern-rom", pc_release_header)

        # 3. Debug internal-probe bundle consolidates passive accelerated-fidelity and
        #    autoplay-strategy disabled telemetry probes; release omits unused strategy-disabled ROM.
        for check_target in (
            "expansion-modern-autoplay-accelerated-fidelity-check",
            "expansion-modern-autoplay-strategy-runtime-check",
        ):
            hdr = make_database_rule_header(debug_db, check_target)
            self.assertIsNotNone(hdr)
            assert hdr is not None
            self.assertIn("expansion-modern-debug-probe-bundle-rom", hdr)

        probe_bundle_rule = make_database_rule(debug_db, "expansion-modern-debug-probe-bundle-rom")
        assert probe_bundle_rule is not None
        for define in (
            "-DFE8_AUTOPLAY_EVENT_TRACE_TEST=1",
            "-DFE8_AUTOPLAY_STRATEGY_RUNTIME_TEST=1",
        ):
            self.assertIn(define, probe_bundle_rule)
        self.assertNotIn("-DFE8_DEBUGTOOLS_DIAGNOSTICS_RUNTIME_TEST=1", probe_bundle_rule)

        strat_release_header = make_database_rule_header(
            release_db, "expansion-modern-autoplay-strategy-runtime-check"
        )
        assert strat_release_header is not None
        self.assertIn("expansion-modern-autoplay-strategy-profile-rom", strat_release_header)
        self.assertNotIn("expansion-modern-autoplay-strategy-disabled-profile-rom", strat_release_header)
        self.assertNotIn("expansion-modern-debug-probe-bundle-rom", strat_release_header)

        # 4. Order-only warmup gate activates ONLY when expansion-modern-linker-check is in
        #    MAKECMDGOALS, never forcing expansion-modern-rom on standalone profile targets.
        standalone_bundle_hdr = make_database_rule_header(
            debug_db, "expansion-modern-flashcart-unit-stat-bundle-rom"
        )
        assert standalone_bundle_hdr is not None
        self.assertNotIn("expansion-modern-rom", standalone_bundle_hdr)

        linker_goal_db = self._make_db(
            "MODERN_DRY_RUN=1",
            "MODERN_CONFIG=debug",
            "MODERN_ABI=aapcs",
            "expansion-modern-linker-check",
        )
        linker_bundle_hdr = make_database_rule_header(
            linker_goal_db, "expansion-modern-flashcart-unit-stat-bundle-rom"
        )
        assert linker_bundle_hdr is not None
        self.assertIn("| expansion-modern-rom", linker_bundle_hdr)


class RecursiveWorklistSummaryTests(unittest.TestCase):
    def test_self_recursive_helpers_converge_across_font_cg_bg_and_box(self):
        obs = {
            "selected_source": "src/rec.c",
            "logical_source": "src/rec.c",
            "global_defined_functions": [
                "RecBg",
                "RecBox",
                "RecCgFlag",
                "RecFont",
                "RecLegacyFont",
                "UseBgReuse",
                "UseBox",
                "UseCg",
                "UseFont",
                "UseLegacyFont",
            ],
            "local_defined_functions": [],
            "direct_calls": [
                {
                    "function": "GetStringFromIndex",
                    "arg_index": 0,
                    "value": 1,
                    "caller": "UseFont",
                    "enclosing_renderers": [
                        [
                            "Text_DrawString",
                            "single_line_system",
                            80,
                            {
                                "font_timeline": {
                                    "base_inherits": True,
                                    "steps": [["call", "RecFont", True]],
                                }
                            },
                        ]
                    ],
                    "enclosing_renderer": "single_line_system",
                    "enclosing_function": "Text_DrawString",
                },
                {
                    "function": "StartCgText",
                    "arg_index": 4,
                    "value": 2,
                    "caller": "UseCg",
                    "viewport_px": 144,
                    "cg_auto_size": True,
                    "cg_context": {
                        "inherits_entry": False,
                        "site_pos": 64,
                        "in_loop": False,
                        "spec": {
                            "func_name": "StartCgText",
                            "x_vals": [10],
                            "fixed_widths": [],
                            "auto_size": True,
                            "box_height": None,
                            "init_flags": [4],
                            "unresolved": None,
                        },
                        "site_nodes": [2],
                    },
                },
                {
                    "function": "StartCgText",
                    "arg_index": 4,
                    "value": 3,
                    "caller": "UseBgReuse",
                    "viewport_px": 200,
                    "cg_box_height": 4,
                    "cg_context": {
                        "inherits_entry": False,
                        "site_pos": 69,
                        "in_loop": False,
                        "spec": {
                            "func_name": "StartCgText",
                            "x_vals": [2],
                            "fixed_widths": [25],
                            "auto_size": False,
                            "box_height": 4,
                            "init_flags": [4],
                            "unresolved": None,
                        },
                        "site_nodes": [2],
                    },
                },
                {
                    "function": "StartCgText",
                    "arg_index": 4,
                    "value": 4,
                    "caller": "UseBgReuse",
                    "viewport_px": 200,
                    "cg_box_height": 4,
                    "cg_context": {
                        "inherits_entry": False,
                        "local_prev_geoms": [
                            {
                                "width_px": 200,
                                "box_height": 4,
                                "auto_size": False,
                                "unresolved": None,
                                "spec": {
                                    "func_name": "StartCgText",
                                    "x_vals": [2],
                                    "fixed_widths": [25],
                                    "auto_size": False,
                                    "box_height": 4,
                                    "init_flags": [4],
                                    "unresolved": None,
                                },
                                "site_pos": 69,
                                "const_tid": 3,
                                "in_loop": False,
                            }
                        ],
                        "pre_callees": [[120, "RecBg"]],
                        "dom_pre_callees": [[120, "RecBg"]],
                        "site_pos": 137,
                        "in_loop": False,
                        "spec": {
                            "func_name": "StartCgText",
                            "x_vals": [255],
                            "fixed_widths": [25],
                            "auto_size": False,
                            "box_height": 4,
                            "init_flags": [4],
                            "unresolved": None,
                        },
                        "site_nodes": [4],
                    },
                },
                {
                    "function": "StartBoxDialogueDrawText",
                    "arg_index": 0,
                    "value": 5,
                    "caller": "UseBox",
                    "box_max_rows": 3,
                    "box_config_timeline": {
                        "mode": "before",
                        "site_node": 3,
                        "site_nodes": [3],
                        "init_caps": [[3, 3, 0]],
                        "init_unresolved": None,
                        "nodes": [
                            ["set", [[3, 3, 0]], None],
                            ["call", "RecBox"],
                            ["box_draw"],
                        ],
                        "edges": [[1], [2], [3], [4]],
                    },
                    "box_initial_page_rows": [0],
                },
                {
                    "function": "GetStringFromIndex",
                    "arg_index": 0,
                    "value": 6,
                    "caller": "UseLegacyFont",
                    "enclosing_renderers": [
                        [
                            "Text_DrawString",
                            "single_line_system",
                            80,
                            {
                                "font_timeline": {
                                    "base_inherits": True,
                                    "steps": [["call", "RecLegacyFont", True]],
                                }
                            },
                        ]
                    ],
                    "enclosing_renderer": "single_line_system",
                    "enclosing_function": "Text_DrawString",
                },
            ],
            "func_font_summaries": {
                "RecFont": {
                    "exit_timelines": [
                        {"base_inherits": True},
                        {
                            "base_inherits": False,
                            "base_styles": ["talk"],
                            "steps": [["call", "RecFont", True]],
                        },
                    ],
                    "call_edges": [
                        {
                            "callee": "RecFont",
                            "timeline": {"base_inherits": False, "base_styles": ["talk"]},
                        }
                    ],
                },
                "UseFont": {
                    "exit_timelines": [
                        {"base_inherits": True, "steps": [["call", "RecFont", True]]}
                    ],
                    "call_edges": [{"callee": "RecFont", "timeline": {"base_inherits": True}}],
                },
                "RecLegacyFont": {
                    "sets_talk": True,
                    "inherits_entry_at_exit": True,
                    "exit_pre_callees": ["RecLegacyFont"],
                    "call_edges": [{"callee": "RecLegacyFont", "local_talk": True}],
                },
                "UseLegacyFont": {
                    "exit_timelines": [
                        {"base_inherits": True, "steps": [["call", "RecLegacyFont", True]]}
                    ],
                    "call_edges": [
                        {"callee": "RecLegacyFont", "timeline": {"base_inherits": True}}
                    ],
                },
            },
            "func_cg_state_summaries": {
                "RecCgFlag": {
                    "nodes": [["cg_flags", "or", [2], None], ["call", "RecCgFlag"]],
                    "edges": [[1, 3], [2], [3]],
                },
                "UseCg": {
                    "nodes": [
                        ["cg_end"],
                        ["cg_start", [4], None],
                        ["call", "RecCgFlag"],
                        ["cg_end"],
                    ],
                    "edges": [[1], [2], [3], [4], [5]],
                    "site_nodes": {"64": [2]},
                },
                "RecBg": {
                    "nodes": [["bg_pos", [1], True, [128], None], ["call", "RecBg"]],
                    "edges": [[1, 3], [2], [3]],
                },
                "UseBgReuse": {
                    "nodes": [
                        ["cg_end"],
                        ["cg_start", [4], None],
                        ["call", "RecBg"],
                        ["cg_start", [4], None],
                        ["cg_end"],
                    ],
                    "edges": [[1], [2], [3], [4], [5], [6]],
                    "site_nodes": {"69": [2], "137": [4]},
                },
            },
            "func_box_config_summaries": {
                "RecBox": {
                    "nodes": [["set", [[5, 5, 5]], None], ["call", "RecBox"]],
                    "edges": [[1, 3], [2], [3]],
                },
                "UseBox": {
                    "nodes": [["set", [[3, 3, 0]], None], ["call", "RecBox"]],
                    "edges": [[1], [2], [3]],
                },
            },
            "func_cg_summaries": {
                "UseCg": {"exit_inherits_entry": False, "has_dom_end_at_exit": True},
                "UseBgReuse": {"exit_inherits_entry": False, "has_dom_end_at_exit": True},
            },
            "integer_arrays": {},
            "global_integer_arrays": {},
            "local_integer_arrays": {},
            "retained_fields": [],
            "array_call_refs": [],
            "shop_calls": [],
            "subtitle_help_targets": [],
            "event_messages": [],
            "event_slot_c_targets": [],
        }

        robs = compiled_inputs.extract_renderer_observations([obs], target_count=10)
        # 1. Font exit summary retains Talk from recursive branch alongside <entry>.
        self.assertIn(1, robs["direct_talk_single_line"])
        self.assertIn(6, robs["direct_talk_single_line"])
        # 2. CG-flag exit summary retains right-align (0x4000 -> anchor recorded for auto CG).
        self.assertTrue(robs["direct_cg_auto_right_anchors"].get(2))
        # 3. BG-position exit summary retains x=128 scroll offset, clamping reused viewport < 200.
        self.assertLess(robs["direct_cg_widths"][4], 200)
        # 4. BoxDialogue exit summary retains (5, 5, 5) alongside (3, 3, 0).
        self.assertIn((5, 5, 5), set(robs["direct_box_configs"][5]))


if __name__ == "__main__":
    unittest.main()
