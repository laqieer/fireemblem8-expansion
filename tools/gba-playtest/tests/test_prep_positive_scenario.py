"""Issue #11 closure + Issue #583: live prep-screen unified SELECT+R debug-hotkey positive proof.

Scenario:    tools/gba-playtest/scenarios/debugtools-ch4-prep-positive-modern-debug.json
Fingerprint: tools/gba-playtest/fingerprints/debugtools-ch4-prep-positive-modern-debug.json

Boots the debug-only ID-4 selector's default Chapter 4 target, follows the
real beginning event to CALL(EventScr_CommonPrep), and proves unified SELECT+R
opens the Debug-Tools hub directly from BOTH supported Prep entry points:

1. Main Prep menu (AtMenu / PrepMenu_CtrlLoop, gBmSt.lock == 2 while
   StdEventEngine and AtMenu each hold one lock): SELECT+R increments
   prepScreenObservedCount 0 -> 1, opens the hub (hubOpenCount 1 -> 2,
   sHubActive 0 -> 1, gBmSt.lock 2 -> 3), a 2nd SELECT+R is reentrancy-safe
   (hubOpenCount stays 2, prepScreenObservedCount 1 -> 2), and B closes the
   hub cleanly back to the still-live main Prep menu (sHubActive 1 -> 0,
   gBmSt.lock 3 -> 2, PLAY_FLAG_PREPSCREEN == 0x10) without exiting Prep or
   opening the stat screen / help box.
2. Ordinary B then exits AtMenu (gBmSt.lock 2 -> 1) and A enters Prep View-Map
   (PrepScreenProc_MapIdle): SELECT+R increments prepScreenObservedCount
   2 -> 3, opens the hub (hubOpenCount 2 -> 3, sHubActive 0 -> 1), a 2nd
   SELECT+R is reentrancy-safe (hubOpenCount stays 3, prepScreenObservedCount
   3 -> 4), and B returns cleanly to still-live prep, re-confirmed at a
   long-run checkpoint.

All evidence is relocation-independent semantic EWRAM state; no proc
ROM-pointer value is asserted as a behavior oracle. Debug-only: the selector
and hotkey are compiled out of a release build.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PLAYTEST_DIR = REPO_ROOT / "tools" / "gba-playtest"
SCENARIOS_DIR = PLAYTEST_DIR / "scenarios"
FINGERPRINTS_DIR = PLAYTEST_DIR / "fingerprints"
NAME = "debugtools-ch4-prep-positive-modern-debug"
SCENARIO_PATH = SCENARIOS_DIR / f"{NAME}.json"
FINGERPRINT_PATH = FINGERPRINTS_DIR / f"{NAME}.json"

PREP_STATE = 0x020210B2      # gPlaySt.chapterIndex
PREP_FLAG = 0x020210B8       # gPlaySt.chapterStateBits (PLAY_FLAG_PREPSCREEN=0x10)
GAME_LOCK = 0x020210F1       # gBmSt.lock (StdEventEngine=1, +AtMenu=2, +Hub=3)
PREP_OBS = 0x02031854        # gDebugToolsProbe.prepScreenObservedCount
HUB_OPEN = 0x02031818        # gDebugToolsProbe.hubOpenCount
SHUB_ACTIVE = 0x02031614     # debugtools_registry.c sHubActive (u8)

# GBA pointer ranges: a semantic probe oracle must never land in any of these.
_POINTER_RANGES = (
    (0x02000000, 0x0203FFFF),
    (0x03000000, 0x03007FFF),
    (0x08000000, 0x0DFFFFFF),
    (0x0E000000, 0x0E00FFFF),
)

sys.path.insert(0, str(PLAYTEST_DIR))
sys.path.insert(0, str(PLAYTEST_DIR / "tests"))
import gba_playtest  # noqa: E402
import host_mode  # noqa: E402

DEBUG_ROM = host_mode.modern_rom("debug")


class PrepPositiveScenarioFilesTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SCENARIO_PATH.exists(), f"missing scenario: {SCENARIO_PATH}")
        self.scenario = gba_playtest.load_scenario(SCENARIO_PATH)

    def test_scenario_parses_enabled(self):
        self.assertEqual(self.scenario.name, NAME)
        self.assertFalse(self.scenario.disabled)

    def test_checkpoint_names_and_order(self):
        names = [c.name for c in self.scenario.checkpoints]
        self.assertEqual(
            names,
            [
                "prep-atmenu-live-before-hotkey",
                "select-r-opens-hub-in-main-prep-menu",
                "main-prep-menu-hub-closed-still-live",
                "prep-mapidle-live-before-hotkey",
                "select-r-opens-hub-in-live-prep",
                "second-select-r-idempotent-and-return-to-prep",
                "prep-still-live-and-stable-longrun",
            ],
        )

    def test_input_includes_unified_select_r_prep_hotkey(self):
        combo = gba_playtest.KEY_BITS["SELECT"] | gba_playtest.KEY_BITS["R"]
        select_r_pulses = [
            frame for frame in self.scenario.inputs if frame.key_mask == combo
        ]
        # 1 on Title (to launch Ch4) + 2 on main Prep menu + 2 on Prep View-Map.
        self.assertGreaterEqual(
            len(select_r_pulses),
            5,
            "must include unified SELECT+R pulses on Title, main Prep menu, and Prep View-Map",
        )
        legacy_select_b = gba_playtest.KEY_BITS["SELECT"] | gba_playtest.KEY_BITS["B"]
        masks = {frame.key_mask for frame in self.scenario.inputs}
        self.assertNotIn(
            legacy_select_b,
            masks,
            "scenario must use unified SELECT+R, not legacy SELECT+B",
        )

    def test_hotkey_observation_and_reentrancy_are_semantic(self):
        by_name = {c.name: c for c in self.scenario.checkpoints}
        for c in self.scenario.checkpoints:
            self.assertFalse(c.framebuffer, f"{c.name} must not be framebuffer-based")

        atmenu_before = {
            p.address: p.expected
            for p in by_name["prep-atmenu-live-before-hotkey"].probes
        }
        atmenu_opened = {
            p.address: p.expected
            for p in by_name["select-r-opens-hub-in-main-prep-menu"].probes
        }
        atmenu_closed = {
            p.address: p.expected
            for p in by_name["main-prep-menu-hub-closed-still-live"].probes
        }
        before = {
            p.address: p.expected
            for p in by_name["prep-mapidle-live-before-hotkey"].probes
        }
        opened = {
            p.address: p.expected
            for p in by_name["select-r-opens-hub-in-live-prep"].probes
        }
        reentry = {
            p.address: p.expected
            for p in by_name["second-select-r-idempotent-and-return-to-prep"].probes
        }
        longrun = {
            p.address: p.expected
            for p in by_name["prep-still-live-and-stable-longrun"].probes
        }

        # 1. Main Prep menu (AtMenu) live before hotkey: lock==2 (event + AtMenu).
        self.assertEqual(atmenu_before[PREP_STATE], "0x04")
        self.assertEqual(atmenu_before[PREP_FLAG], "0x10")
        self.assertEqual(atmenu_before[GAME_LOCK], "0x02")
        self.assertEqual(atmenu_before[PREP_OBS], "0x00000000")
        self.assertEqual(atmenu_before[HUB_OPEN], "0x00000001")
        self.assertEqual(atmenu_before[SHUB_ACTIVE], "0x00")

        # SELECT+R opens Debug-Tools directly from the main Prep menu without exiting AtMenu
        # (owned display session uses context Proc blocking, preserving foreign lock == 2).
        self.assertEqual(atmenu_opened[PREP_FLAG], "0x10")
        self.assertEqual(atmenu_opened[GAME_LOCK], "0x02")
        self.assertEqual(atmenu_opened[PREP_OBS], "0x00000001")
        self.assertEqual(atmenu_opened[HUB_OPEN], "0x00000002")
        self.assertEqual(atmenu_opened[SHUB_ACTIVE], "0x01")

        # 2nd SELECT+R is idempotent and B closes back to still-live AtMenu (lock returns to 2).
        self.assertEqual(atmenu_closed[PREP_FLAG], "0x10")
        self.assertEqual(atmenu_closed[GAME_LOCK], "0x02")
        self.assertEqual(atmenu_closed[PREP_OBS], "0x00000002")
        self.assertEqual(atmenu_closed[HUB_OPEN], "0x00000002")
        self.assertEqual(atmenu_closed[SHUB_ACTIVE], "0x00")

        # 2. Ordinary B exits AtMenu (lock drops 2->1) and A enters Prep View-Map (MapIdle).
        self.assertEqual(before[PREP_STATE], "0x04")
        self.assertEqual(before[PREP_FLAG], "0x10")
        self.assertEqual(before[GAME_LOCK], "0x01")
        self.assertEqual(before[PREP_OBS], "0x00000002")
        self.assertEqual(before[HUB_OPEN], "0x00000002")
        self.assertEqual(before[SHUB_ACTIVE], "0x00")

        # SELECT+R also opens Debug-Tools from Prep View-Map.
        self.assertEqual(opened[PREP_OBS], "0x00000003")
        self.assertEqual(opened[HUB_OPEN], "0x00000003")
        self.assertEqual(opened[PREP_FLAG], "0x10")
        self.assertEqual(opened[SHUB_ACTIVE], "0x01")

        # Reentrancy in View-Map: hubOpenCount stays 3, prepObs increments once to 4, B closes cleanly.
        self.assertEqual(reentry[HUB_OPEN], "0x00000003")
        self.assertEqual(reentry[PREP_OBS], "0x00000004")
        self.assertEqual(reentry[PREP_FLAG], "0x10")
        self.assertEqual(reentry[SHUB_ACTIVE], "0x00")

        # Long-run: prep still live with hub cleanly closed.
        self.assertEqual(longrun[PREP_STATE], "0x04")
        self.assertEqual(longrun[PREP_FLAG], "0x10")
        self.assertEqual(longrun[GAME_LOCK], "0x01")
        self.assertEqual(longrun[HUB_OPEN], "0x00000003")
        self.assertEqual(longrun[SHUB_ACTIVE], "0x00")

    def test_no_probe_asserts_a_relocated_pointer_value(self):
        # Post-remediation invariant: every prep-positive oracle is a semantic
        # scalar (flag/counter/state), never a relocated ROM/RAM pointer.
        for c in self.scenario.checkpoints:
            for p in c.probes:
                if p.expected is None or p.size < 4:
                    continue
                value = int(p.expected, 16)
                in_ptr = any(lo <= value <= hi for lo, hi in _POINTER_RANGES)
                self.assertFalse(
                    in_ptr,
                    f"{c.name} probe 0x{p.address:08x} asserts pointer-range value {p.expected}",
                )

    def test_committed_fingerprint_matches(self):
        self.assertTrue(FINGERPRINT_PATH.exists(), f"missing: {FINGERPRINT_PATH}")
        fp = gba_playtest.validate_fingerprint(
            json.loads(FINGERPRINT_PATH.read_text(encoding="utf-8")),
            str(FINGERPRINT_PATH),
            policy="behavior",
        )
        self.assertEqual(fp["scenario"], NAME)
        self.assertEqual(len(fp["checkpoints"]), 7)


@host_mode.live_artifact_testcase("prep-positive runtime coverage")
class PrepPositiveRuntimeTests(unittest.TestCase):
    """Category B (tests/host_mode.py): host-only mode skips this class
    before the ROM is touched; normal mode is unchanged."""

    def test_debug_rom_matches_committed_fingerprint(self):
        host_mode.require_built_rom(DEBUG_ROM, "modern debug ROM")
        scenario = gba_playtest.load_scenario(SCENARIO_PATH)
        expected = gba_playtest.validate_fingerprint(
            json.loads(FINGERPRINT_PATH.read_text(encoding="utf-8")),
            str(FINGERPRINT_PATH),
            policy="behavior",
        )
        actual = host_mode.capture_live_or_skip(  # blank SRAM
            DEBUG_ROM, scenario, label="prep-positive runtime coverage"
        )
        differences = gba_playtest.compare_fingerprints(expected, actual, policy="behavior")
        self.assertEqual(differences, [], f"prep-positive: {differences}")


if __name__ == "__main__":
    unittest.main()
