"""
Issue #6 starter-feature runtime scenarios (reuses the issue #13 gba-playtest
harness; no new framework).

Schema/pointer-audit checks (StarterHookScenarioSchemaTests) always run,
including in host-only mode. The ELF probe-binding checks
(StarterProbeBindingTests) and libmGBA runtime verifications
(StarterHookRuntimeTests) are Category B live-artifact classes guarded by
tests/host_mode.py: they skip before probing any repository ROM/ELF in
host-only mode, and in normal mode run when the corresponding built modern
ELFs/ROMs exist (skipping explicitly when artifacts are absent).
"""

import os
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PLAYTEST_DIR = REPO_ROOT / "tools" / "gba-playtest"
SCENARIOS_DIR = PLAYTEST_DIR / "scenarios"
FINGERPRINTS_DIR = PLAYTEST_DIR / "fingerprints"
TESTS_DIR = Path(__file__).resolve().parent
for path in (PLAYTEST_DIR, TESTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import gba_playtest  # noqa: E402
import check_starter_probe_addresses  # noqa: E402
import host_mode  # noqa: E402

POSITIVE = "starter-hook-modern-debug"
NEGATIVE = "starter-hook-negative-modern-debug"

# Pointer-like value bands (mirrors the pointer-oracle audit intent): a probe
# expectation must never assert a live ROM/RAM pointer value.
_POINTER_BANDS = (
    (0x02000000, 0x0203FFFF),  # EWRAM
    (0x03000000, 0x03007FFF),  # IWRAM
    (0x08000000, 0x09FFFFFF),  # ROM
)


def _is_pointer_like(value, size):
    if size != 4:
        return False
    return any(low <= value <= high for (low, high) in _POINTER_BANDS)


class StarterHookScenarioSchemaTests(unittest.TestCase):
    """Always-on: the committed scenario/fingerprint pairs are well-formed,
    enabled, and only ever assert semantic scalars (never a pointer)."""

    def _scenario(self, name):
        return gba_playtest.load_scenario(SCENARIOS_DIR / (name + ".json"))

    def _fingerprint(self, name):
        path = FINGERPRINTS_DIR / (name + ".json")
        import json
        return gba_playtest.validate_fingerprint(
            json.loads(path.read_text(encoding="utf-8")), str(path), policy="behavior"
        )

    def test_both_scenarios_parse_and_are_enabled(self):
        for name in (POSITIVE, NEGATIVE):
            scenario = self._scenario(name)
            self.assertFalse(getattr(scenario, "disabled", False),
                             "%s must not be a stub/disabled scenario" % name)
            self.assertTrue(scenario.checkpoints, "%s needs checkpoints" % name)

    def test_both_fingerprints_validate(self):
        for name in (POSITIVE, NEGATIVE):
            fp = self._fingerprint(name)
            self.assertEqual(fp["scenario"], name)

    def test_probes_are_semantic_scalars_not_pointers(self):
        import json
        for name in (POSITIVE, NEGATIVE):
            data = json.loads((FINGERPRINTS_DIR / (name + ".json")).read_text(encoding="utf-8"))
            for cp in data["checkpoints"]:
                for probe in cp.get("probes", []):
                    value = int(probe["value"], 16)
                    self.assertFalse(
                        _is_pointer_like(value, probe["size"]),
                        "%s checkpoint %r probe %s asserts a pointer-like value %s"
                        % (name, cp["name"], probe["address"], probe["value"]),
                    )

    def test_both_scenarios_resolve_the_same_real_combat(self):
        """Both scenarios must reach a genuine battle (enemy 15/15 -> 15/0),
        so the probe delta is attributable to real combat, not a faked write."""
        import json
        for name in (POSITIVE, NEGATIVE):
            data = json.loads((FINGERPRINTS_DIR / (name + ".json")).read_text(encoding="utf-8"))
            after = None
            for cp in data["checkpoints"]:
                if "dead" in cp["name"]:
                    after = cp
            self.assertIsNotNone(after, "%s must probe the post-hit enemy state" % name)
            curhp = [p for p in after["probes"] if p["address"] == "0x0202eba7"][0]
            self.assertEqual(int(curhp["value"], 16), 0,
                             "%s enemy must actually die in real combat" % name)


@host_mode.live_artifact_testcase("starter probe ELF binding coverage")
class StarterProbeBindingTests(unittest.TestCase):
    """Category B (tests/host_mode.py): verify starter probe expressions against
    built modern debug/release starter and default ELFs."""

    def _check_elf_bindings(self, label, cases, **check_kwargs):
        resolved = [
            (host_mode.modern_elf(config, build_root=build_root), name)
            for build_root, config, name in cases
        ]
        missing = [
            str(elf)
            for elf, _ in resolved
            if not elf.is_file()
        ]
        if missing:
            raise unittest.SkipTest(
                "%s probe binding ELFs not built: %s" % (label, ", ".join(missing))
            )
        for elf, name in resolved:
            check_starter_probe_addresses.check_bindings(
                elf,
                SCENARIOS_DIR / (name + ".json"),
                FINGERPRINTS_DIR / (name + ".json"),
                **check_kwargs,
            )

    def test_probe_addresses_bind_to_current_debug_and_release_elves(self):
        self._check_elf_bindings(
            "starter",
            (
                (
                    host_mode.MODERN_STARTER_BUILD_ROOT,
                    "debug",
                    "starter-hook-modern-debug",
                ),
                (
                    host_mode.MODERN_BUILD_ROOT,
                    "debug",
                    "starter-hook-negative-modern-debug",
                ),
                (
                    host_mode.MODERN_STARTER_BUILD_ROOT,
                    "release",
                    "starter-hook-clean-modern-release",
                ),
                (
                    host_mode.MODERN_BUILD_ROOT,
                    "release",
                    "starter-hook-clean-negative-modern-release",
                ),
            ),
        )

    def test_danger_overlay_probe_addresses_bind_to_current_elves(self):
        self._check_elf_bindings(
            "danger-overlay",
            (
                (
                    host_mode.MODERN_STARTER_BUILD_ROOT,
                    "debug",
                    "starter-danger-overlay-modern-debug",
                ),
                (
                    host_mode.MODERN_BUILD_ROOT,
                    "debug",
                    "starter-danger-overlay-negative-modern-debug",
                ),
                (
                    host_mode.MODERN_STARTER_BUILD_ROOT,
                    "release",
                    "starter-danger-overlay-modern-release",
                ),
                (
                    host_mode.MODERN_BUILD_ROOT,
                    "release",
                    "starter-danger-overlay-negative-modern-release",
                ),
            ),
            symbol="gExpansionDangerOverlayProbe",
            probe_size=5 * 4,
            checkpoint_markers=("overlay",),
        )


@host_mode.live_artifact_testcase("starter-hook runtime coverage")
class StarterHookRuntimeTests(unittest.TestCase):
    """Runtime libmGBA verification against built profile ROMs (skips unless a
    caller supplies them)."""

    def _verify(self, rom_env, scenario_name):
        rom = os.environ.get(rom_env)
        if not rom or not Path(rom).is_file():
            raise unittest.SkipTest("%s not set to a built ROM" % rom_env)
        rom_path = Path(rom)
        elf_path = rom_path.with_suffix(".elf")
        if not elf_path.is_file():
            raise unittest.SkipTest("%s exact linked ELF not built: %s" % (rom_env, elf_path))
        import json
        resolver = gba_playtest.ElfSymbolResolver(elf_path)
        scenario = gba_playtest.load_scenario(
            SCENARIOS_DIR / (scenario_name + ".json"),
            resolver,
        )
        expected = gba_playtest.validate_fingerprint(
            json.loads((FINGERPRINTS_DIR / (scenario_name + ".json")).read_text(encoding="utf-8")),
            scenario_name,
            resolver,
            policy="behavior",
        )
        actual = host_mode.capture_live_or_skip(
            rom_path,
            scenario,
            label="starter-hook runtime coverage",
        )
        diffs = gba_playtest.compare_fingerprints(expected, actual, policy="behavior")
        self.assertEqual(diffs, [], "runtime mismatch for %s:\n%s" % (scenario_name, "\n".join(diffs)))

    def test_positive_hook_scenario_on_starter_profile_rom(self):
        self._verify("STARTER_HOOK_ROM", POSITIVE)

    def test_negative_hook_scenario_on_default_rom(self):
        self._verify("STARTER_HOOK_NEGATIVE_ROM", NEGATIVE)


if __name__ == "__main__":
    unittest.main()
