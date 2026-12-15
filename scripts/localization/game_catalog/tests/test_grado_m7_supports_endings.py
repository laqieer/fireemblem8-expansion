"""Regression tests for Restoration of Grado M7 (#335 / TC-GRADO-M7-001)."""

from __future__ import annotations

import importlib.util
import pathlib
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]


def _load_m7_verifier():
    spec = importlib.util.spec_from_file_location(
        "verify_m7_slice",
        REPO_ROOT / "examples/restoration-of-grado/m7/verify_m7_slice.py",
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class GradoM7SupportsEndingsTests(unittest.TestCase):
    def test_m7_support_graph_26_owners_44_reciprocal_pairs(self) -> None:
        mod = _load_m7_verifier()
        res = mod.check_support_graph(REPO_ROOT)
        self.assertEqual(res["owners"], 26)
        self.assertEqual(res["reciprocal_pairs"], 44)
        self.assertEqual(res["directed_edges"], 88)
        self.assertEqual(res["stale_links"], 0)

    def test_m7_policy_and_reserved_exclusions(self) -> None:
        mod = _load_m7_verifier()
        res = mod.check_support_policy_and_reserved(REPO_ROOT)
        self.assertEqual(res["reserved_verified"], 7)
        self.assertEqual(res["romantic_only"], ["SUP-033"])
        self.assertEqual(res["conversations"], 132)
        self.assertEqual(res["paired_endings"], 44)
        self.assertEqual(res["solo_endings"], 26)

    def test_m7_trilingual_support_textbox_render_probes(self) -> None:
        mod = _load_m7_verifier()
        res = mod.check_support_textbox(REPO_ROOT)
        self.assertGreaterEqual(res["probed_records"], 2265)
        self.assertLessEqual(res["max_measured_px"], 240)

    def test_m7_native_c_support_and_paired_ending_controls(self) -> None:
        mod = _load_m7_verifier()
        res = mod.check_native_tests(REPO_ROOT)
        self.assertGreaterEqual(res["native_output_lines"], 4)

    def test_m7_reference_profile_negative_control(self) -> None:
        mk = (REPO_ROOT / "examples/restoration-of-grado/project.mk").read_text(encoding="utf-8")
        self.assertIn("FE8_PROJECT_REPLACE := code", mk)
        self.assertIn("FE8_PROJECT_SOURCE_supports := examples/restoration-of-grado/data/supports.json", mk)
        self.assertIn("src/ending_details.c=examples/restoration-of-grado/providers/ending_details.c", mk)


if __name__ == "__main__":
    unittest.main()
