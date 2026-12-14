import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
PLAYTEST_DIR = TESTS_DIR.parent
ROOT = Path(__file__).resolve().parents[3]
for _extra_path in (str(PLAYTEST_DIR), str(TESTS_DIR)):
    if _extra_path not in sys.path:
        sys.path.insert(0, _extra_path)

import gba_playtest
from test_accelerated_fidelity import profile_data
from test_run_until import run_until_data


def _temporary_directory(prefix: str):
    build_root = ROOT / "build"
    build_root.mkdir(exist_ok=True)
    return tempfile.TemporaryDirectory(prefix=prefix, dir=build_root)


def _scenario_schema_fixtures():
    return (
        ("v1-fixed", 1, None, valid_scenario, lambda data: data["checkpoints"][0]),
        (
            "v2-run-until",
            2,
            None,
            run_until_data,
            lambda data: data["run_until"]["checkpoint"],
        ),
        (
            "v3-normal-fidelity",
            3,
            gba_playtest.EXECUTION_PROFILE_NORMAL_FIDELITY,
            lambda: profile_data(gba_playtest.EXECUTION_PROFILE_NORMAL_FIDELITY),
            lambda data: data["run_until"]["checkpoint"],
        ),
        (
            "v3-accelerated-fidelity",
            3,
            gba_playtest.EXECUTION_PROFILE_ACCELERATED_FIDELITY,
            lambda: profile_data(gba_playtest.EXECUTION_PROFILE_ACCELERATED_FIDELITY),
            lambda data: data["run_until"]["checkpoint"],
        ),
    )


def valid_scenario():
    return {
        "schema_version": 1,
        "name": "unit-test",
        "frames": [{"start": 2, "end": 3, "keys": ["A", "RIGHT"]}],
        "checkpoints": [
            {
                "name": "checkpoint",
                "frame": 5,
                "framebuffer": True,
                "probes": [
                    {"address": "0x02000000", "size": 4, "expected": "0x00000000"},
                    {"address": "0x03000000", "size": 1},
                ],
            }
        ],
    }


def sram_hash_scenario():
    """Same as valid_scenario(), but with sram_hash enabled on the sole
    checkpoint -- the required precondition for sram_hash_exclude_ranges,
    used as the base fixture for SramHashExcludeRangeTests below."""
    data = valid_scenario()
    data["checkpoints"][0]["sram_hash"] = True
    return data


class ScenarioParsingTests(unittest.TestCase):
    def test_parses_frame_state_and_probes(self):
        scenario = gba_playtest.parse_scenario_data(valid_scenario())
        self.assertEqual(scenario.inputs[0].key_mask, (1 << 0) | (1 << 4))
        self.assertEqual(scenario.checkpoints[0].probes[0].address, 0x02000000)
        self.assertEqual(scenario.checkpoints[0].probes[0].binding, "0x02000000")

    def test_rejects_unknown_key_name(self):
        data = valid_scenario()
        data["frames"][0]["keys"] = ["FIRE"]
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "invalid key name.*FIRE"):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_non_string_key_name(self):
        data = valid_scenario()
        data["frames"][0]["keys"] = [["A"]]
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "only string"):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_unmapped_addresses(self):
        for address in ("0x01000000", "0x03008000"):
            with self.subTest(address=address):
                data = valid_scenario()
                data["checkpoints"][0]["probes"][0]["address"] = address
                with self.assertRaisesRegex(gba_playtest.PlaytestError, "must be in"):
                    gba_playtest.parse_scenario_data(data)

    def test_rejects_unaligned_and_address_region_boundary_crossing_probe(self):
        data = valid_scenario()
        data["checkpoints"][0]["probes"][0]["address"] = "0x02000002"
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "aligned"):
            gba_playtest.parse_scenario_data(data)

        for _, end in gba_playtest.RAM_RANGES:
            address = f"0x{end - 2:08x}"
            with self.subTest(address=address):
                data = valid_scenario()
                data["checkpoints"][0]["probes"][0]["address"] = address
                with self.assertRaisesRegex(
                    gba_playtest.PlaytestError, "crosses the address region boundary"
                ) as raised:
                    gba_playtest.parse_scenario_data(data)
                self.assertNotIn("RAM", str(raised.exception))

    def test_rejects_overlapping_frame_ranges(self):
        data = valid_scenario()
        data["frames"].append({"start": 3, "end": 4, "keys": []})
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "overlaps"):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_unknown_fields(self):
        data = valid_scenario()
        data["surprise"] = True
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "unknown field.*surprise"):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "duplicate.json"
            path.write_text(
                '{"schema_version":1,"name":"first","name":"second",'
                '"frames":[],"checkpoints":[]}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(gba_playtest.PlaytestError, "duplicate JSON key"):
                gba_playtest.load_scenario(path)

    def test_disabled_stub_requires_blocker(self):
        data = valid_scenario()
        data["disabled"] = True
        data["checkpoints"] = []
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "blocker is required"):
            gba_playtest.parse_scenario_data(data)

        data["blocker"] = "Needs a deterministic route."
        scenario = gba_playtest.parse_scenario_data(data)
        self.assertTrue(scenario.disabled)


class SramHashExcludeRangeTests(unittest.TestCase):
    """Negative-path coverage for gba_playtest.py's
    sram_hash_exclude_ranges parsing (docs/save_format.md's "SRAM hash
    policy: exact vs. normalized"), plus the valid boundary cases."""

    def test_rejects_ranges_without_sram_hash(self):
        data = valid_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [{"offset": 0, "length": 1}]
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, "sram_hash_exclude_ranges requires sram_hash true"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_empty_list_of_ranges(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = []
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, "sram_hash_exclude_ranges must be a non-empty array"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_non_list_ranges(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = {"offset": 0, "length": 1}
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, "sram_hash_exclude_ranges must be a non-empty array"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_malformed_range_object(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = ["not-an-object"]
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "must be an object"):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_range_missing_a_key(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [{"offset": 0}]
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, "missing required field.*length"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_range_with_extra_key(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [
            {"offset": 0, "length": 1, "surprise": True}
        ]
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, "unknown field.*surprise"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_non_int_offset(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [{"offset": "0", "length": 1}]
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, r"\.offset must be an integer from 0 through"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_negative_offset(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [{"offset": -1, "length": 1}]
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, r"\.offset must be an integer from 0 through"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_out_of_bounds_offset(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [
            {"offset": gba_playtest.SRAM_IMAGE_SIZE, "length": 1}
        ]
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, r"\.offset must be an integer from 0 through"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_non_int_length(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [{"offset": 0, "length": "1"}]
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, r"\.length must be an integer from 1 through"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_zero_length(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [{"offset": 0, "length": 0}]
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, r"\.length must be an integer from 1 through"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_too_large_length(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [
            {"offset": 0, "length": gba_playtest.SRAM_IMAGE_SIZE + 1}
        ]
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError, r"\.length must be an integer from 1 through"
        ):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_offset_plus_length_overflow(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [
            {"offset": gba_playtest.SRAM_IMAGE_SIZE - 1, "length": 2}
        ]
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "exceeds the"):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_overlapping_ranges(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [
            {"offset": 0, "length": 4},
            {"offset": 2, "length": 4},
        ]
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "overlaps or is not ordered"):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_same_offset_ranges(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [
            {"offset": 4, "length": 2},
            {"offset": 4, "length": 2},
        ]
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "overlaps or is not ordered"):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_out_of_order_ranges(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [
            {"offset": 8, "length": 2},
            {"offset": 4, "length": 2},
        ]
        with self.assertRaisesRegex(gba_playtest.PlaytestError, "overlaps or is not ordered"):
            gba_playtest.parse_scenario_data(data)

    def test_rejects_more_than_64_ranges(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [
            {"offset": offset, "length": 1} for offset in range(0, 130, 2)
        ]
        self.assertEqual(len(data["checkpoints"][0]["sram_hash_exclude_ranges"]), 65)
        with self.assertRaisesRegex(
            gba_playtest.PlaytestError,
            r"checkpoint 'checkpoint' has 65 ranges, exceeding the 64-range limit",
        ):
            gba_playtest.parse_scenario_data(data)

    def test_accepts_one_range_covering_whole_sram(self):
        data = sram_hash_scenario()
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = [
            {"offset": 0, "length": gba_playtest.SRAM_IMAGE_SIZE}
        ]
        scenario = gba_playtest.parse_scenario_data(data)
        self.assertEqual(
            scenario.checkpoints[0].sram_hash_exclude_ranges,
            ((0, gba_playtest.SRAM_IMAGE_SIZE),),
        )

    def test_accepts_exactly_64_ordered_non_overlapping_ranges(self):
        data = sram_hash_scenario()
        ranges = [{"offset": offset, "length": 1} for offset in range(0, 128, 2)]
        self.assertEqual(len(ranges), 64)
        data["checkpoints"][0]["sram_hash_exclude_ranges"] = ranges
        scenario = gba_playtest.parse_scenario_data(data)
        self.assertEqual(len(scenario.checkpoints[0].sram_hash_exclude_ranges), 64)
        self.assertEqual(
            scenario.checkpoints[0].sram_hash_exclude_ranges,
            tuple((offset, 1) for offset in range(0, 128, 2)),
        )

    def _load_json_scenario(self, data: dict, filename: str = "scenario.json"):
        with _temporary_directory("gba-scenario-sram-exclude-") as temporary:
            path = Path(temporary) / filename
            path.write_text(json.dumps(data), encoding="utf-8")
            return gba_playtest.load_scenario(path)

    def test_accepts_absent_and_valid_ranges_across_all_schema_profiles(self):
        valid_ranges = [{"offset": 0, "length": 1}, {"offset": 8, "length": 4}]
        expected_ranges = ((0, 1), (8, 4))
        for (
            label,
            schema_version,
            profile_name,
            builder,
            checkpoint_of,
        ) in _scenario_schema_fixtures():
            for sram_hash in (False, True):
                with self.subTest(fixture=label, case="absent", sram_hash=sram_hash):
                    data = builder()
                    checkpoint = checkpoint_of(data)
                    checkpoint["sram_hash"] = sram_hash
                    checkpoint.pop("sram_hash_exclude_ranges", None)
                    scenario = self._load_json_scenario(data, f"{label}-absent.json")
                    self.assertEqual(scenario.schema_version, schema_version)
                    if profile_name is not None:
                        self.assertIsNotNone(scenario.execution_profile)
                        self.assertEqual(scenario.execution_profile.name, profile_name)
                    self.assertEqual(scenario.checkpoints[0].sram_hash, sram_hash)
                    self.assertEqual(scenario.checkpoints[0].sram_hash_exclude_ranges, ())

            with self.subTest(fixture=label, case="valid-non-empty", sram_hash=True):
                data = builder()
                checkpoint = checkpoint_of(data)
                checkpoint["sram_hash"] = True
                checkpoint["sram_hash_exclude_ranges"] = valid_ranges
                scenario = self._load_json_scenario(data, f"{label}-valid.json")
                self.assertEqual(scenario.schema_version, schema_version)
                if profile_name is not None:
                    self.assertIsNotNone(scenario.execution_profile)
                    self.assertEqual(scenario.execution_profile.name, profile_name)
                self.assertTrue(scenario.checkpoints[0].sram_hash)
                self.assertEqual(
                    scenario.checkpoints[0].sram_hash_exclude_ranges,
                    expected_ranges,
                )

            with self.subTest(fixture=label, case="valid-non-empty-without-sram-hash"):
                data = builder()
                checkpoint = checkpoint_of(data)
                checkpoint["sram_hash"] = False
                checkpoint["sram_hash_exclude_ranges"] = valid_ranges
                with self.assertRaises(gba_playtest.PlaytestError) as raised:
                    self._load_json_scenario(data, f"{label}-disabled-sram-hash.json")
                self.assertIn("sram_hash_exclude_ranges", str(raised.exception))

    def test_rejects_null_ranges_across_all_schema_profiles(self):
        for (
            label,
            _schema_version,
            _profile_name,
            builder,
            checkpoint_of,
        ) in _scenario_schema_fixtures():
            for sram_hash in (None, False, True):
                with self.subTest(fixture=label, sram_hash=sram_hash):
                    data = builder()
                    checkpoint = checkpoint_of(data)
                    if sram_hash is None:
                        checkpoint.pop("sram_hash", None)
                    else:
                        checkpoint["sram_hash"] = sram_hash
                    checkpoint["sram_hash_exclude_ranges"] = None
                    with _temporary_directory("gba-scenario-sram-null-") as temporary:
                        path = Path(temporary) / f"{label}-null.json"
                        serialized = json.dumps(data)
                        self.assertIn('"sram_hash_exclude_ranges": null', serialized)
                        path.write_text(serialized, encoding="utf-8")
                        with self.assertRaises(gba_playtest.PlaytestError) as raised:
                            gba_playtest.load_scenario(path)
                    self.assertIn("sram_hash_exclude_ranges", str(raised.exception))
                    with self.assertRaises(gba_playtest.PlaytestError) as raised_direct:
                        gba_playtest.parse_scenario_data(data)
                    self.assertIn("sram_hash_exclude_ranges", str(raised_direct.exception))

    def test_rejects_empty_and_non_array_ranges_across_all_schema_profiles(self):
        invalid_values = (
            ("empty-array", []),
            ("empty-object", {}),
            ("range-object", {"offset": 0, "length": 1}),
            ("string", "0:1"),
        )
        for (
            label,
            _schema_version,
            _profile_name,
            builder,
            checkpoint_of,
        ) in _scenario_schema_fixtures():
            for value_label, invalid_value in invalid_values:
                for sram_hash in (False, True):
                    with self.subTest(
                        fixture=label,
                        value=value_label,
                        sram_hash=sram_hash,
                    ):
                        data = builder()
                        checkpoint = checkpoint_of(data)
                        checkpoint["sram_hash"] = sram_hash
                        checkpoint["sram_hash_exclude_ranges"] = invalid_value
                        with self.assertRaises(gba_playtest.PlaytestError) as raised:
                            self._load_json_scenario(data, f"{label}-{value_label}.json")
                        self.assertIn("sram_hash_exclude_ranges", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
