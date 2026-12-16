import base64
import hashlib
import json
import lzma
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

from scripts.fonttools.cjk.inventory import CjkFontError, _runtime_catalog_usage, check_generated_files
from scripts.fonttools.cjk.package import FEHRR_SOURCES, _read_fehrr_lock, check_compact_assets
from scripts.fonttools.cjk.package import compact_asset_filenames, write_resource_index
from scripts.fonttools.cjk.resource_index import (
    ENVELOPE_KIND,
    MAX_INDEX_BYTES,
    ResourceIndexError,
    decode_index,
    encode_index,
    encode_like_index,
)


ROOT = Path(__file__).resolve().parents[4]
SOURCE_FIXTURE_PATHS = (
    "fonts", "graphics/fonts/cjk", "src", "include", "texts",
    "assets", "reports", "scripts/generated_data",
)


def copy_source_fixture(source, destination):
    for relative in SOURCE_FIXTURE_PATHS:
        shutil.copytree(
            source / relative, destination / relative,
            ignore=shutil.ignore_patterns("*.o", "__pycache__"),
        )
    for arguments in (("init", "--quiet"), ("add", "--", "src", "include")):
        subprocess.run(["git", "-C", str(destination), *arguments], check=True)


def ensure_compile_context():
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
    return ctx_path


class ResourceIndexTests(unittest.TestCase):
    def test_fehrr_fresh_plain_roots_produce_identical_packed_outputs(self):
        outputs = []
        with tempfile.TemporaryDirectory() as temporary:
            for name in ("first", "second"):
                root = Path(temporary) / name
                for relative in ("fonts/cjk", "graphics/fonts/cjk"):
                    shutil.copytree(ROOT / relative, root / relative)
                for representation in ("plain", "packed"):
                    result = subprocess.run(
                        [
                            sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                            "--root", str(root), "repack-index",
                            "--index", "fehrr", "--format", representation,
                        ],
                        cwd=ROOT, capture_output=True, text=True, timeout=180,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    if representation == "plain":
                        plain_checksum = hashlib.sha256((root / FEHRR_SOURCES).read_bytes()).hexdigest()
                manifest_path = root / "graphics/fonts/cjk/manifest.json"
                valid_manifest = manifest_path.read_bytes()
                stale = json.loads(valid_manifest)
                stale["sources"]["fehrr_priority"]["sha256"] = plain_checksum
                manifest_path.write_bytes(encode_index(stale))
                paths = {
                    FEHRR_SOURCES, "graphics/fonts/cjk/manifest.json",
                    *(asset[kind]["path"] for asset in stale["assets"].values()
                      for kind in ("bitmap", "codepoints", "widths")),
                }
                before = {path: (root / path).read_bytes() for path in paths}
                with self.assertRaisesRegex(CjkFontError, "FEHRR priority provenance drifted"):
                    check_compact_assets(root)
                for path, data in before.items():
                    self.assertTrue((root / path).read_bytes() == data, path + " changed on refusal")
                manifest_path.write_bytes(valid_manifest)
                check_compact_assets(root)
                outputs.append({
                    path: (root / path).read_bytes()
                    for path in (FEHRR_SOURCES, "graphics/fonts/cjk/manifest.json")
                })
        for path in outputs[0]:
            self.assertTrue(outputs[0][path] == outputs[1][path], path + " packed outputs differ")

    def test_runtime_catalog_usage_reads_the_selected_root_without_changing_cwd(self):
        from scripts.localization.game_catalog import build as catalog

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for prefix in ("src", "include", "texts", "fonts/cjk", "graphics/fonts", "assets"):
                shutil.copytree(
                    ROOT / prefix, root / prefix,
                    ignore=shutil.ignore_patterns("*.o", "__pycache__"),
                )
            for arguments in (("init", "--quiet"), ("add", "--", "src", "include")):
                subprocess.run(["git", "-C", str(root), *arguments], check=True)
            mapping_path = root / catalog.DEFAULT_MAPPING_PATH
            mapping = json.loads(mapping_path.read_bytes())
            mapping["rows"][0]["source"] = {
                "kind": "authored", "translation_key": "selected_root_zero",
            }
            mapping_path.write_text(json.dumps(mapping), encoding="utf-8")
            authored_path = root / catalog.DEFAULT_AUTHORED_PATHS["ja"]
            authored = json.loads(authored_path.read_bytes())
            authored["strings"]["selected_root_zero"] = "一一"
            authored_path.write_text(json.dumps(authored, ensure_ascii=False), encoding="utf-8")
            ctx_path = ensure_compile_context()
            cwd = Path.cwd()
            strings, records, counts = _runtime_catalog_usage(
                root, "ja", compile_context_path=ctx_path
            )
            self.assertEqual(Path.cwd(), cwd)
            self.assertEqual(strings["system"][0], "一一")
            self.assertEqual(len(records), sum(counts.values()))
            registry = root / "assets/portrait_registry.json"
            original = registry.read_bytes()
            try:
                registry.unlink()
                with self.assertRaises(ValueError):
                    _runtime_catalog_usage(root, "ja", compile_context_path=ctx_path)
                registry.write_text("{}", encoding="utf-8")
                with self.assertRaises(ValueError):
                    _runtime_catalog_usage(root, "ja", compile_context_path=ctx_path)
            finally:
                registry.write_bytes(original)
            literal_source = next(
                row["source"]["regional_sources"]["ja"]["provenance"]["source_path"]
                for row in mapping["rows"]
                if row["source"].get("regional_sources", {}).get("ja", {}).get("kind")
                == "literal"
            )
            literal_path = root / literal_source
            literal_bytes = literal_path.read_bytes()
            literal_path.unlink()
            with self.assertRaisesRegex(ValueError, "source_path"):
                _runtime_catalog_usage(root, "ja", compile_context_path=ctx_path)
            literal_path.write_bytes(literal_bytes)
            subprocess.run(
                ["git", "-C", str(root), "rm", "--cached", "--quiet", "--", literal_source],
                check=True,
            )
            with self.assertRaisesRegex(ValueError, "not committed"):
                _runtime_catalog_usage(root, "ja", compile_context_path=ctx_path)

    def test_schema2_repack_rejects_invalid_lock_provenance_without_writing(self):
        for field, value in (
            ("schema_version", 2), ("schema_version", True),
            ("repository", "https://example.invalid/unrelated"),
            ("commit", "not-a-commit"), ("tree_sha256", "not-a-tree"),
        ):
            with self.subTest(field=field, value=value), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                for prefix in ("fonts/cjk", "graphics/fonts/cjk"):
                    shutil.copytree(ROOT / prefix, root / prefix)
                lock_path = root / FEHRR_SOURCES
                lock = decode_index(lock_path.read_bytes())
                target = lock if field == "schema_version" else lock["source"]
                target[field] = value
                data = encode_index(lock)
                lock_path.write_bytes(data)
                manifest_path = root / "graphics/fonts/cjk/manifest.json"
                manifest = json.loads(manifest_path.read_bytes())
                manifest["sources"]["fehrr_priority"]["sha256"] = hashlib.sha256(data).hexdigest()
                manifest_path.write_bytes(encode_index(manifest))
                before = {path: path.read_bytes() for path in (lock_path, manifest_path)}
                with self.assertRaisesRegex(CjkFontError, "provenance"):
                    write_resource_index(root, "fehrr", packed=True)
                self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_repack_without_a_legacy_priority_binding_refuses_without_mutation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for prefix in ("fonts/cjk", "graphics/fonts/cjk"):
                shutil.copytree(ROOT / prefix, root / prefix)
            baseline = (root / "fonts/cjk/febuilder-baseline-manifest.json").read_bytes()
            (root / "fonts/cjk/febuilder-manifest.json").write_bytes(baseline)
            report_path = "fonts/cjk/reports/febuilder-generation-report.json"
            report = json.loads((root / report_path).read_bytes())
            manifest_path = root / "graphics/fonts/cjk/manifest.json"
            manifest = json.loads(manifest_path.read_bytes())
            total = aligned = 0
            for job in json.loads(baseline)["jobs"]:
                prefix = job["locale"] + "." + ("system" if job["styles"] == ["item"] else "talk")
                names = compact_asset_filenames(prefix)
                for kind, filename in names.items():
                    data = (root / "fonts/cjk/febuilder-baseline" / filename).read_bytes()
                    relative = "graphics/fonts/cjk/" + filename
                    (root / relative).write_bytes(data)
                    manifest["assets"][prefix][kind] = {
                        "path": relative, "byte_count": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                    total += len(data)
                    aligned += (len(data) + 3) & ~3
                codepoints = (root / "graphics/fonts/cjk" / names["codepoints"]).read_bytes()
                scalars = struct.unpack("<" + "I" * (len(codepoints) // 4), codepoints)
                (root / "fonts/cjk" / job["corpus"]["path"]).write_text(
                    "".join(chr(scalar) for scalar in scalars), encoding="utf-8",
                )
                manifest["assets"][prefix]["glyph_count"] = len(scalars)
            manifest["schema_version"] = 1
            manifest["sources"]["febuilder_manifest"]["sha256"] = hashlib.sha256(baseline).hexdigest()
            manifest["sources"].pop("fehrr_priority")
            manifest["sources"]["febuilder_package"] = {
                "disposition": "temporary maintainer artifact under build/tmp; not committed",
                "payload_tree_sha256": report["payloadTreeSha256"],
                "full_tree_sha256": report["fullTreeSha256"],
                "package_report_sha256": hashlib.sha256((root / report_path).read_bytes()).hexdigest(),
            }
            manifest["rom_budget"] = {
                "payload_bytes": total, "four_byte_aligned_blob_bytes": aligned, "bytes_per_glyph": 69,
            }
            manifest_path.write_bytes(encode_index(manifest))
            check_compact_assets(root)
            paths = (FEHRR_SOURCES, "graphics/fonts/cjk/manifest.json")
            before = {path: (root / path).read_bytes() for path in paths}
            with self.assertRaises(CjkFontError):
                write_resource_index(root, "fehrr", packed=True)
            self.assertEqual({path: (root / path).read_bytes() for path in paths}, before)
            result = subprocess.run(
                [sys.executable, "-B", "-m", "scripts.fonttools.cjk", "--root", str(root),
                 "repack-index", "--index", "fehrr", "--format", "packed"],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 1)
            self.assertTrue(result.stderr.startswith("error:"), result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual({path: (root / path).read_bytes() for path in paths}, before)

    def test_unpaired_surrogate_keys_and_values_fail_through_the_typed_boundary(self):
        cases = (b'{"value":"\\ud800"}', b'{"\\udfff":"value"}', b'{"value":["\\ud800"]}')
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "index.json"
            previous = encode_index({"value": "unchanged"}, packed=True)
            for plain in cases:
                wrapped = json.dumps({
                    "kind": ENVELOPE_KIND, "version": 1, "encoding": "xz-base64",
                    "decoded_bytes": len(plain),
                    "payload": base64.b64encode(lzma.compress(plain)).decode(),
                }).encode()
                for stored in (plain, wrapped):
                    with self.subTest(operation="decode", plain=plain, packed=stored is wrapped):
                        with self.assertRaises(ResourceIndexError):
                            decode_index(stored)
                value = json.loads(plain)
                for packed in (False, True):
                    with self.subTest(operation="encode", plain=plain, packed=packed):
                        with self.assertRaises(ResourceIndexError):
                            encode_index(value, packed=packed)
                        path.write_bytes(previous)
                        with self.assertRaises(ResourceIndexError):
                            encode_like_index(value, path, packed=packed)
                        self.assertEqual(path.read_bytes(), previous)
            valid = b'{"value":"\\ud83d\\ude00"}'
            value = {"value": "\U0001F600"}
            self.assertEqual(decode_index(valid), value)
            for packed in (False, True):
                self.assertEqual(decode_index(encode_index(value, packed=packed)), value)

    def test_parser_limits_are_reported_as_resource_errors_in_both_formats(self):
        envelope = json.loads(encode_index({"value": 0}, packed=True))
        cases = (
            b'{"value":' + b"[" * 16000 + b"0" + b"]" * 16000 + b"}",
            b'{"value":' + b"1" * 5000 + b"}",
        )
        for plain in cases:
            packed = json.dumps({
                **envelope, "decoded_bytes": len(plain),
                "payload": base64.b64encode(lzma.compress(plain)).decode(),
            }).encode()
            for name, data in (("plain", plain), ("packed", packed)):
                with self.subTest(format=name, input_bytes=len(plain)):
                    with self.assertRaises(ResourceIndexError):
                        decode_index(data)

    def test_decoder_memory_bound_rejects_a_valid_large_dictionary_stream(self):
        value = {"glyphs": [0x4E00]}
        plain = encode_index(value)
        stream = bytearray(lzma.compress(plain))
        header_end = 12 + (stream[12] + 1) * 4
        self.assertEqual(bytes(stream[14:16]), b"\x21\x01")
        # A valid 64 MiB dictionary header avoids allocating a huge encoder fixture.
        stream[16] = 28
        stream[header_end - 4:header_end] = struct.pack(
            "<I", zlib.crc32(stream[12:header_end - 4])
        )
        self.assertEqual(lzma.decompress(stream, memlimit=80 * 1024 * 1024), plain)
        envelope = json.loads(encode_index(value, packed=True))
        envelope["payload"] = base64.b64encode(stream).decode()
        with self.assertRaises(ResourceIndexError):
            decode_index(json.dumps(envelope).encode())

    def test_cli_rejection_retains_the_original_codec_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for relative in ("fonts/cjk", "graphics/fonts/cjk"):
                shutil.copytree(ROOT / relative, root / relative)
            for broken in (
                b"invalid index",
                b'{"value":' + b"[" * 16000 + b"0" + b"]" * 16000 + b"}",
            ):
                with self.subTest(input_bytes=len(broken)):
                    (root / FEHRR_SOURCES).write_bytes(broken)
                    paths = (FEHRR_SOURCES, "graphics/fonts/cjk/manifest.json")
                    before = {path: (root / path).read_bytes() for path in paths}
                    result = subprocess.run(
                        [
                            sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                            "--root", str(root), "repack-index",
                            "--index", "fehrr", "--format", "packed",
                        ],
                        cwd=ROOT, capture_output=True, text=True, timeout=180,
                    )
                    self.assertEqual(result.returncode, 1)
                    self.assertTrue(result.stderr.startswith("error:"), result.stderr)
                    with self.assertRaises(ResourceIndexError) as failure:
                        decode_index(broken)
                    self.assertIn(str(failure.exception), result.stderr)
                    self.assertEqual({path: (root / path).read_bytes() for path in paths}, before)

    def test_non_finite_numbers_are_rejected_in_both_formats_and_encoding(self):
        envelope = json.loads(encode_index({"value": 0}, packed=True))
        for token in ("NaN", "Infinity", "-Infinity", "1e999", "-1e999"):
            plain = ('{"value":' + token + "}").encode()
            wrapped = {
                **envelope, "decoded_bytes": len(plain),
                "payload": base64.b64encode(lzma.compress(plain)).decode(),
            }
            inputs = (
                ("plain", lambda: decode_index(plain)),
                ("packed", lambda: decode_index(json.dumps(wrapped).encode())),
                ("encode", lambda: encode_index({"value": float(token)})),
            )
            for operation, call in inputs:
                with self.subTest(token=token, operation=operation):
                    with self.assertRaises(ResourceIndexError):
                        call()

    def test_representable_exponents_round_trip_in_both_formats(self):
        for number in (1e308, -1e308):
            value = {"value": number}
            for packed in (False, True):
                with self.subTest(number=number, packed=packed):
                    self.assertEqual(decode_index(encode_index(value, packed=packed)), value)

    def test_existing_index_is_plain_byte_stable_and_losslessly_packable(self):
        original = (ROOT / "fonts/cjk/fehrr-sources.json").read_bytes()
        value = decode_index(original)
        plain = encode_index(value)
        self.assertEqual(decode_index(plain), value)
        self.assertEqual(encode_index(decode_index(plain)), plain)
        packed = encode_index(value, packed=True)
        self.assertLess(len(packed), len(plain))
        self.assertEqual(decode_index(packed), value)
        self.assertEqual(encode_index(value, packed=True), packed)
        self.assertEqual(decode_index(original), value)
        self.assertEqual(encode_like_index(value, ROOT / "fonts/cjk/fehrr-sources.json"), original)

    def test_invalid_or_unbounded_envelopes_fail_explicitly(self):
        envelope = json.loads(encode_index({"source": "glyphs"}, packed=True))
        compressed = base64.b64decode(envelope["payload"])
        nested = json.dumps(envelope).encode()
        cases = [
            {**envelope, "version": 2},
            {**envelope, "version": True},
            {**envelope, "unknown": "field"},
            {**envelope, "encoding": "unknown"},
            {**envelope, "decoded_bytes": MAX_INDEX_BYTES + 1},
            {**envelope, "decoded_bytes": True},
            {**envelope, "decoded_bytes": envelope["decoded_bytes"] + 1},
            {**envelope, "payload": "%%%"},
            *({**envelope, "payload": value} for value in (None, False, 1, [], {})),
            {**envelope, "decoded_bytes": len(nested), "payload": base64.b64encode(
                lzma.compress(nested)
            ).decode()},
            {**envelope, "payload": base64.b64encode(compressed[:-4]).decode()},
            {**envelope, "payload": base64.b64encode(compressed + b"x").decode()},
            {**envelope, "payload": base64.b64encode(compressed * 2).decode()},
            {**envelope, "payload": base64.b64encode(
                compressed[:-8] + bytes(8)
            ).decode()},
            {**envelope, "decoded_bytes": 1, "payload": base64.b64encode(
                lzma.compress(b" " * (MAX_INDEX_BYTES + 1))
            ).decode()},
        ]
        for number, case in enumerate(cases):
            with self.subTest(number=number):
                with self.assertRaises(ResourceIndexError):
                    decode_index(json.dumps(case).encode())
        for data in (b"[]", b"\xff", b'{"a":1,"a":2}', b" " * (MAX_INDEX_BYTES + 1)):
            with self.subTest(length=len(data)):
                with self.assertRaises(ResourceIndexError):
                    decode_index(data)

    def test_writer_preserves_representation_and_does_not_replace_invalid_input(self):
        original = {"glyphs": [1, 2]}
        changed = {"glyphs": [1, 2, 3]}
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "index.json"
            self.assertEqual(encode_like_index(original, path), encode_index(original))
            for packed in (False, True):
                path.write_bytes(encode_index(original, packed=packed))
                encoded = encode_like_index(changed, path)
                self.assertEqual(encoded, encode_index(changed, packed=packed))
                self.assertEqual(decode_index(encoded), changed)
            for invalid in (
                b"invalid index",
                json.dumps({
                    "kind": ENVELOPE_KIND, "version": 1, "encoding": "xz-base64",
                    "decoded_bytes": 1, "payload": "!",
                }).encode(),
            ):
                path.write_bytes(invalid)
                with self.assertRaises(ResourceIndexError) as caught:
                    encode_like_index(changed, path)
                self.assertIn(str(path), str(caught.exception))
                self.assertEqual(path.read_bytes(), invalid)

    def test_unchanged_packed_json_keeps_a_valid_alternate_encoder_stream(self):
        value = {"glyphs": [0x4E00, 0x4E01]}
        standard = encode_index(value, packed=True)
        alternate = json.loads(standard)
        alternate["payload"] = base64.b64encode(
            lzma.compress(encode_index(value), preset=0)
        ).decode()
        stored = (json.dumps(alternate, indent=2, sort_keys=True) + "\n").encode()
        self.assertNotEqual(stored, standard)
        self.assertEqual(decode_index(stored), value)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "index.json"
            path.write_bytes(stored)
            self.assertEqual(encode_like_index(value, path), stored)
            self.assertEqual(encode_like_index(value, path, packed=True), stored)
            self.assertEqual(encode_like_index(value, path, packed=False), encode_index(value))
            changed = {"glyphs": [0x4E00, 0x4E01, 0x4E02]}
            result = encode_like_index(changed, path)
            self.assertEqual(decode_index(result), changed)

    def test_actual_priority_reader_keeps_physical_checksum_boundary(self):
        original = (ROOT / FEHRR_SOURCES).read_bytes()
        value = decode_index(original)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / FEHRR_SOURCES
            path.parent.mkdir(parents=True)
            for packed in (False, True):
                with self.subTest(packed=packed):
                    stored = encode_index(value, packed=packed)
                    path.write_bytes(stored)
                    priority = {
                        "path": FEHRR_SOURCES,
                        "sha256": hashlib.sha256(stored).hexdigest(),
                        "policy": "FEHRR original-game glyphs and widths before FEBuilderGBA fallback",
                    }
                    self.assertEqual(
                        _read_fehrr_lock(root, {"fehrr_priority": priority}), value
                    )
                    priority["sha256"] = hashlib.sha256(b"not stored bytes").hexdigest()
                    with self.assertRaisesRegex(CjkFontError, "provenance drifted"):
                        _read_fehrr_lock(root, {"fehrr_priority": priority})

    def test_actual_cli_round_trips_both_indexes_with_existing_consumers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "first"
            copy_source_fixture(ROOT, root)
            originals = {
                relative: (root / relative).read_bytes()
                for relative in (
                    FEHRR_SOURCES, "fonts/cjk/runtime_usage.json",
                    "fonts/cjk/inventory.json", "graphics/fonts/cjk/manifest.json",
                )
            }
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
            before_assets = check_compact_assets(root)
            for index, relative in (
                ("fehrr", FEHRR_SOURCES),
                ("runtime-usage", "fonts/cjk/runtime_usage.json"),
            ):
                originally_packed = json.loads(originals[relative]).get("kind") == ENVELOPE_KIND
                formats = ("plain", "packed") if originally_packed else ("packed", "plain")
                for representation in formats:
                    with self.subTest(index=index, format=representation):
                        fresh_root = None
                        if index == "runtime-usage" and representation == "packed":
                            self.assertNotEqual(
                                json.loads((root / relative).read_bytes()).get("kind"),
                                ENVELOPE_KIND,
                            )
                            plain_record = json.loads(
                                (root / "fonts/cjk/inventory.json").read_bytes()
                            )["outputs"][relative]
                            fresh_root = Path(temporary) / "second"
                            copy_source_fixture(root, fresh_root)
                        result = subprocess.run(
                            [
                                sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                                "--root", str(root), "repack-index",
                                "--index", index, "--format", representation,
                                "--compile-context", str(ctx_path),
                            ],
                            cwd=ROOT, capture_output=True, text=True, timeout=180,
                        )
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        stored = (root / relative).read_bytes()
                        self.assertEqual(
                            json.loads(stored).get("kind") == ENVELOPE_KIND,
                            representation == "packed",
                        )
                        self.assertEqual(
                            encode_index(decode_index(stored)),
                            encode_index(decode_index(originals[relative])),
                        )
                        if fresh_root is not None:
                            result = subprocess.run(
                                [
                                    sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                                    "--root", str(fresh_root), "repack-index",
                                    "--index", index, "--format", "packed",
                                    "--compile-context", str(ctx_path),
                                ],
                                cwd=ROOT, capture_output=True, text=True, timeout=180,
                            )
                            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                            for path in (
                                relative, "fonts/cjk/inventory.json",
                                "graphics/fonts/cjk/manifest.json",
                            ):
                                self.assertEqual(
                                    (fresh_root / path).read_bytes(), (root / path).read_bytes()
                                )
                            inventory_path = root / "fonts/cjk/inventory.json"
                            valid_inventory = inventory_path.read_bytes()
                            stale_inventory = json.loads(valid_inventory)
                            stale_inventory["outputs"][relative] = plain_record
                            stale_inventory_bytes = encode_index(stale_inventory)
                            inventory_path.write_bytes(stale_inventory_bytes)
                            manifest_path = root / "graphics/fonts/cjk/manifest.json"
                            valid_manifest = manifest_path.read_bytes()
                            stale_manifest = json.loads(valid_manifest)
                            stale_manifest["sources"]["inventory"]["sha256"] = hashlib.sha256(
                                stale_inventory_bytes
                            ).hexdigest()
                            manifest_path.write_bytes(encode_index(stale_manifest))
                            check_compact_assets(root)
                            owned_outputs = set(stale_inventory["outputs"]) | {
                                "fonts/cjk/inventory.json",
                                "graphics/fonts/cjk/manifest.json", FEHRR_SOURCES,
                            }
                            unchanged = {
                                path: (root / path).read_bytes() for path in owned_outputs
                            }
                            result = subprocess.run(
                                [
                                    sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                                    "--root", str(root), "repack-index",
                                    "--index", "runtime-usage", "--format", "plain",
                                    "--compile-context", str(ctx_path),
                                ],
                                cwd=ROOT, capture_output=True, text=True, timeout=180,
                            )
                            self.assertNotEqual(result.returncode, 0)
                            self.assertIn("error:", result.stderr)
                            self.assertEqual(
                                {path: (root / path).read_bytes() for path in owned_outputs},
                                unchanged,
                            )
                            inventory_path.write_bytes(valid_inventory)
                            manifest_path.write_bytes(valid_manifest)
                        after_assets = check_compact_assets(root)
                        for path, data in before_assets.items():
                            if path not in (FEHRR_SOURCES, "graphics/fonts/cjk/manifest.json"):
                                self.assertEqual(after_assets[path], data)
                        # The next runtime-usage repack checks the final FEHRR state.
                        if index != "fehrr" or representation != formats[-1]:
                            generated = check_generated_files(
                                root, compile_context_path=ctx_path
                            )
                            self.assertEqual(
                                generated["fonts/cjk/runtime_usage.json"],
                                (root / "fonts/cjk/runtime_usage.json").read_bytes(),
                            )
            for relative in (FEHRR_SOURCES, "fonts/cjk/runtime_usage.json"):
                packed = json.loads(originals[relative]).get("kind") == ENVELOPE_KIND
                self.assertEqual(
                    (root / relative).read_bytes(),
                    encode_index(decode_index(originals[relative]), packed=packed),
                )
            inventory_path = "fonts/cjk/inventory.json"
            usage_path = "fonts/cjk/runtime_usage.json"
            usage = (root / usage_path).read_bytes()
            expected_inventory = json.loads(originals[inventory_path])
            expected_inventory["outputs"][usage_path] = {
                "byte_count": len(usage), "sha256": hashlib.sha256(usage).hexdigest(),
            }
            self.assertEqual(
                encode_index(json.loads((root / inventory_path).read_bytes())),
                encode_index(expected_inventory),
            )
            expected_manifest = json.loads(originals["graphics/fonts/cjk/manifest.json"])
            for key, relative in (("inventory", inventory_path), ("fehrr_priority", FEHRR_SOURCES)):
                expected_manifest["sources"][key]["sha256"] = hashlib.sha256(
                    (root / relative).read_bytes()
                ).hexdigest()
            self.assertEqual(
                encode_index(json.loads((root / "graphics/fonts/cjk/manifest.json").read_bytes())),
                encode_index(expected_manifest),
            )
            broken = root / FEHRR_SOURCES
            broken.write_bytes(b"invalid index")
            before = {relative: (root / relative).read_bytes() for relative in originals}
            result = subprocess.run(
                [
                    sys.executable, "-B", "-m", "scripts.fonttools.cjk",
                    "--root", str(root), "repack-index",
                    "--index", "fehrr", "--format", "packed",
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=180,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("error:", result.stderr)
            self.assertEqual(
                {relative: (root / relative).read_bytes() for relative in originals}, before
            )


if __name__ == "__main__":
    unittest.main()
