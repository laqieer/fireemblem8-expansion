"""Regression & qualification tests for Restoration of Grado M9 (#337 / TC-GRADO-M9-001)."""

from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _eval_project_make_var(var_name: str, project: str, profile: str = "") -> list[str]:
    cmd = [
        "make", "--no-print-directory", "-s", "NODEP=1", "MODERN_DRY_RUN=1",
        f"FE8_PROJECT={project}",
        "--eval", f"print-grado-m9-var:; @echo $({var_name})",
        "print-grado-m9-var",
    ]
    if profile:
        cmd.append(f"FE8_PROJECT_PROFILE={profile}")
    cp = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    return cp.stdout.strip().split()


class GradoM9EconomyDifficultyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_module(
            "grado_verify_m9_slice",
            "examples/restoration-of-grado/m9/verify_m9_slice.py",
        )

    def test_m9_static_anchors_shops_promotions_and_tradeoffs(self) -> None:
        res = self.verifier.check_m9_economy_and_anchors(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["chapters_audited"], 22)
        self.assertEqual(res["easy_malus_range"], [2, 3])
        self.assertEqual(res["hard_bonus_range"], [2, 3])
        self.assertEqual(res["shops_audited"], 7)
        self.assertGreaterEqual(res["shop_items_total"], 50)
        self.assertEqual(len(res["promotion_item_types_present"]), 7)
        self.assertEqual(res["free_promotion_items_total"], 9)
        self.assertEqual(res["free_promotion_item_quantities"]["ITEM_MASTERSEAL"], 3)
        self.assertEqual(res["shop_promotion_item_quantities"]["ITEM_MASTERSEAL"], 1)
        self.assertEqual(res["playable_roster_joined"], 26)
        self.assertEqual(res["tradeoff_families_audited"], 9)
        self.assertEqual(res["tradeoff_non_dominance_authority"], "check_native")
        self.assertEqual(res["deploy_slots"]["CH-18"], 12)
        self.assertEqual(res["deploy_slots"]["CH-FINAL"], 12)
        self.assertIn("subjective", res["subjective_playtest_boundary"].lower())

    def test_m9_native_c_economy_difficulty_nogrind_shops_and_promotions(self) -> None:
        res = self.verifier.check_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["anchors_verified"], 8)
        self.assertGreaterEqual(res["min_anchor_hit_pct"], 75)
        self.assertGreater(res["min_anchor_dmg"], 0)
        self.assertEqual(res["boss_dream_terrain_id"], 0x1D)
        self.assertEqual(res["boss_dream_terrain_avoid"], 20)
        self.assertEqual(res["boss_dream_terrain_def"], 1)
        self.assertGreaterEqual(res["boss_dream_non_legendary_min_hit"], 75)
        self.assertGreater(res["boss_dream_non_legendary_min_dmg"], 0)
        self.assertTrue(res["ch08_krahl_fought_before_clear"])
        self.assertTrue(res["ch08_postclear_rewards_deferred"])
        self.assertEqual(res["difficulty_chapter_runs"], 66)
        self.assertEqual(res["easy_boss_bug_neg_controls_verified"], 3)
        self.assertEqual(res["reinforcement_spawners_verified"], 11)
        self.assertEqual(res["story_map_chapters_verified"], 22)
        self.assertEqual(res["linear_transitions_verified"], 22)
        self.assertEqual(res["optional_branches_verified"], 4)
        self.assertGreaterEqual(res["mnc2_neg_controls_verified"], 3)
        self.assertTrue(res["no_grind_sim_passed"])
        self.assertEqual(res["no_grind_anchor_bands_reached"], 8)
        self.assertEqual(res["no_grind_deploy_cap_chapters_enforced"], 20)
        self.assertEqual(res["no_grind_ch09_prebattle_deployed"], 9)
        self.assertTrue(res["no_grind_bench_exclusion_neg_verified"])
        self.assertTrue(res["no_grind_miss_control_verified"])
        self.assertTrue(res["no_grind_nosferatu_drain_control_verified"])
        self.assertTrue(res["resource_budget_sim_passed"])
        self.assertTrue(res["legal_turn_clearability_passed"])
        self.assertEqual(res["legal_turn_chapters_cleared"], 20)
        self.assertGreater(res["legal_turn_total_turns"], 0)
        self.assertGreater(res["legal_turn_player_actions"], 0)
        self.assertGreater(res["legal_turn_enemy_phase_actions"], 0)
        self.assertGreater(res["legal_turn_enemy_phase_combats"], 0)
        self.assertGreater(res["legal_turn_enemy_staff_casts"], 0)
        self.assertGreater(res["legal_turn_enemy_status_staff_hits"], 0)
        self.assertGreater(res["legal_turn_turn_events_fired"], 0)
        self.assertTrue(res["legal_turn_ch16_fissures_opened"])
        self.assertGreater(res["legal_turn_heals_executed"], 0)
        self.assertGreater(res["legal_turn_restores_executed"], 0)
        self.assertGreater(res["legal_turn_terrain_heals_applied"], 0)
        self.assertGreater(res["legal_turn_terrain_hp_restored"], 0)
        self.assertGreater(res["legal_turn_chests_opened"], 0)
        self.assertEqual(res["legal_turn_teleport_violations"], 0)
        self.assertEqual(res["legal_turn_double_action_violations"], 0)
        self.assertEqual(res["legal_turn_range_violations"], 0)
        self.assertTrue(res["legal_turn_secondary_weapon_control_verified"])
        self.assertTrue(res["legal_turn_exposed_escort_rejected"])
        self.assertTrue(res["legal_turn_regen_neg_control_verified"])
        self.assertTrue(res["legal_turn_sleep_control_verified"])
        self.assertTrue(res["legal_turn_restore_control_verified"])
        self.assertTrue(res["legal_turn_blocked_route_rejected"])
        self.assertEqual(res["legal_turn_blocked_route_controls_verified"], 2)
        self.assertGreater(res["no_grind_combat_exp"], 0)
        self.assertGreater(res["no_grind_staff_exp"], 0)
        self.assertEqual(res["no_grind_exp_budget"], res["no_grind_combat_exp"] + res["no_grind_staff_exp"])
        self.assertGreater(res["no_grind_heals_executed"], 0)
        self.assertGreater(res["no_grind_hp_lost_total"], 0)
        self.assertGreaterEqual(res["no_grind_hp_levelup_gap_total"], 0)
        self.assertGreater(res["no_grind_hp_healed_total"], 0)
        # In production FE8 (src/bmbattle.c::UpdateUnitFromBattle), level-up changeHP increments
        # maxHP while curHP stays unchanged, creating an unfilled maxHP-curHP deficit alongside
        # combat retaliation damage. Total HP restored by AddUnitHp cannot exceed their sum.
        self.assertLessEqual(
            res["no_grind_hp_healed_total"],
            res["no_grind_hp_lost_total"] + res["no_grind_hp_levelup_gap_total"],
        )
        self.assertEqual(res["no_grind_staff_uses_consumed"], res["no_grind_heals_executed"])
        self.assertEqual(
            res["no_grind_gold_spent"] + res["no_grind_gold_remaining"],
            res["mandatory_only_final_gold"],
        )
        self.assertTrue(res["no_grind_strip_healing_neg_control_failed"])
        self.assertEqual(res["no_grind_strip_healing_fail_reason"], "healing_supply_exhausted")
        self.assertTrue(res["no_grind_strip_gold_neg_control_failed"])
        self.assertIn(
            res["no_grind_strip_gold_fail_reason"],
            ("insufficient_gold", "weapon_supply_exhausted", "healing_supply_exhausted"),
        )
        self.assertTrue(res["no_grind_unkillable_neg_control_failed"])
        self.assertEqual(res["no_grind_unkillable_fail_reason"], "enemy_unkillable")
        self.assertEqual(res["no_grind_unkillable_combat_exp"], 0)
        self.assertTrue(res["no_grind_strip_weapons_neg_control_failed"])
        self.assertEqual(res["no_grind_strip_weapons_fail_reason"], "weapon_supply_exhausted")
        self.assertEqual(res["no_grind_chests_opened"], 15)
        self.assertEqual(res["no_grind_lockpick_uses_consumed"], 13)
        self.assertEqual(res["no_grind_chest_key_uses_consumed"], 2)
        self.assertEqual(res["no_grind_chest_key_gold_spent"], 300)
        self.assertTrue(res["no_grind_ch04_separate_route_verified"])
        self.assertTrue(res["chest_missing_registration_neg_controls_verified"])
        self.assertTrue(res["no_grind_no_key_opener_neg_controls_verified"])
        self.assertTrue(res["no_grind_strip_keys_neg_control_failed"])
        self.assertEqual(res["no_grind_strip_keys_chests_opened"], 0)
        self.assertEqual(res["no_grind_strip_keys_gold_lost"], 11000)
        self.assertEqual(res["neutral_ch18_gold"], 42300)
        self.assertEqual(res["neutral_final_gold"], 43800)
        self.assertEqual(res["mandatory_only_final_gold"], 41300)
        self.assertGreater(res["high_choice_final_gold"], res["neutral_final_gold"])
        self.assertGreater(res["neutral_final_gold"], res["low_choice_final_gold"])
        self.assertEqual(res["tradeoff_choices_verified"], 9)
        self.assertEqual(len(res["tradeoff_families"]), 9)
        self.assertTrue(res["tradeoff_families"]["CH-14:STATE-VILLAGE"]["verified"])
        for fam, info in res["tradeoff_families"].items():
            self.assertTrue(info["verified"], f"tradeoff family not verified via production consumers: {fam}")
        self.assertEqual(res["shops_verified"], 7)
        self.assertGreaterEqual(res["shop_items_verified"], 50)
        self.assertEqual(res["promotable_roster_verified"], 20)
        self.assertGreaterEqual(res["promotion_neg_controls_verified"], 46)
        self.assertEqual(res["free_promotion_items"], 9)
        self.assertEqual(res["free_promotion_items_by_type"]["ITEM_MASTERSEAL"], 3)
        self.assertEqual(sum(res["free_promotion_items_by_type"].values()), 9)
        self.assertTrue(res["missing_promo_reward_neg_control_failed"])
        for tid in (
            "TEST-DIFFICULTY-ANCHORS",
            "TEST-DIFF-CLEARABLE",
            "TEST-DIFF-NOGRIND",
            "TEST-ECONOMY",
            "TEST-SHOP",
            "TEST-PROMOTION",
        ):
            self.assertIn(tid, res["tests"])

    def test_m9_evaluated_make_profile_isolation(self) -> None:
        grado_ch00 = "examples/restoration-of-grado/src/ch00_events.c"
        grado_wm = "src/worldmap_path.c=examples/restoration-of-grado/providers/worldmap_path.c"
        grado_bm = "src/bmmenu.c=examples/restoration-of-grado/providers/bmmenu.c"

        self.assertNotIn(grado_ch00, _eval_project_make_var("FE8_PROJECT_C_SOURCES", "default"))
        self.assertNotIn(grado_ch00, _eval_project_make_var("FE8_PROJECT_C_SOURCES", "restoration-of-grado", "reference"))
        self.assertIn(grado_ch00, _eval_project_make_var("FE8_PROJECT_C_SOURCES", "restoration-of-grado", "primary"))

        for prof_args in (("default",), ("restoration-of-grado", "reference")):
            repls = set(_eval_project_make_var("FE8_PROJECT_CODE_REPLACEMENTS", *prof_args))
            self.assertNotIn(grado_wm, repls)
            self.assertNotIn(grado_bm, repls)
        primary_repls = set(_eval_project_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "restoration-of-grado", "primary"))
        self.assertIn(grado_wm, primary_repls)
        self.assertIn(grado_bm, primary_repls)

    def test_m9_negative_controls_missing_rom_fails_closed(self) -> None:
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m9-missing-rom-", dir=build_dir) as tmp:
            fake = pathlib.Path(tmp)
            with self.assertRaisesRegex(self.verifier.M9VerificationError, "missing built primary ROM or ELF"):
                self.verifier.check_m9_emulator(fake / "nope.gba", fake / "nope.elf", repo_root=REPO_ROOT)

    def test_m9_negative_control_missing_chest_master_seal_fails_closed(self) -> None:
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m9-missing-promo-", dir=build_dir) as tmp:
            overlay = pathlib.Path(tmp)
            (overlay / "src/data").mkdir(parents=True, exist_ok=True)
            (overlay / "src/data/items.json").symlink_to(REPO_ROOT / "src/data/items.json")
            (overlay / "graphics/map/layout").mkdir(parents=True, exist_ok=True)
            (overlay / "graphics/map/layout/grado").symlink_to(REPO_ROOT / "graphics/map/layout/grado")
            ov_src = overlay / "examples/restoration-of-grado/src"
            ov_src.mkdir(parents=True, exist_ok=True)
            (overlay / "examples/restoration-of-grado/providers").symlink_to(
                REPO_ROOT / "examples/restoration-of-grado/providers"
            )
            for p in (REPO_ROOT / "examples/restoration-of-grado/src").glob("ch*_events.c"):
                if p.name == "ch12_events.c":
                    orig = p.read_text(encoding="utf-8")
                    needle = "SVAL(EVT_SLOT_3, ITEM_MASTERSEAL)\n    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)"
                    self.assertIn(needle, orig)
                    mutated = orig.replace(
                        needle,
                        "/* chest Master Seal removed for negative control */",
                        1,
                    )
                    (ov_src / p.name).write_text(mutated, encoding="utf-8")
                else:
                    (ov_src / p.name).symlink_to(p)
            with self.assertRaisesRegex(
                self.verifier.M9VerificationError,
                "insufficient free promotion item supply for ITEM_MASTERSEAL",
            ):
                self.verifier.check_m9_economy_and_anchors(overlay)

    def test_m9_negative_control_promo_use_availability_requires_exact_menu_disabled(self) -> None:
        validate = self.verifier._validate_promo_use_availability
        validate("neg_ok", 2, False)
        for bad in (None, 0, 1, 3):
            with self.assertRaisesRegex(self.verifier.M9VerificationError, "MENU_DISABLED \\(2\\)"):
                validate("neg_bad", bad, False)
        validate("pos_ok", 1, True)
        for bad in (None, 0, 2, 3):
            with self.assertRaisesRegex(self.verifier.M9VerificationError, "MENU_ENABLED \\(1\\)"):
                validate("pos_bad", bad, True)

    def test_m9_negative_control_closed_shop_requires_open_unit_action_menu(self) -> None:
        check = self.verifier._assert_shop_absent_in_open_action_menu
        menu_proc = 0x089F2DA0
        menu_item_proc = 0x089F2DE0
        menu_def = 0x089E6804
        wait_def = 0x089E6BAC + 28 * 0x24
        vendor_def = 0x089E6BAC + 18 * 0x24
        common_kw = dict(
            expected_chapter=16,
            shop_cmd="CH-15 Vendor (med_refuse_closed)",
            menu_proc_addr=menu_proc,
            unit_action_menu_def_addr=menu_def,
            menu_item_proc_addr=menu_item_proc,
            wait_def_addr=wait_def,
            shop_def_addr=vendor_def,
        )

        # Positive control: expected chapter + open Unit Action Menu + Wait ENABLED (1) + shop absent
        valid_open_cap = {
            "gplayst+0x0e": 16,
            "sprocarray+0x0": menu_proc,
            "sprocarray+0x30": menu_def,
            "sprocarray+0x6c": menu_item_proc,
            "sprocarray+0x9c": wait_def,
            "sprocarray+0xa9": 1,
        }
        self.assertIsNone(check(valid_open_cap, **common_kw))

        # Positive control: explicit MENU_NOTSHOWN (3) also accepted when menu + Wait are present
        valid_notshown_cap = dict(
            valid_open_cap,
            **{
                "sprocarray+0xd8": menu_item_proc,
                "sprocarray+0x108": vendor_def,
                "sprocarray+0x115": 3,
            },
        )
        self.assertEqual(check(valid_notshown_cap, **common_kw), 3)

        # Missing-menu negative controls: empty capture or chapter-only capture MUST fail closed!
        with self.assertRaisesRegex(self.verifier.M9VerificationError, "unexpected chapter"):
            check({}, **common_kw)
        with self.assertRaisesRegex(self.verifier.M9VerificationError, "MenuProc .* not captured"):
            check({"gplayst+0x0e": 16}, **common_kw)

        # Wrong-chapter negative control
        wrong_ch_cap = dict(valid_open_cap, **{"gplayst+0x0e": 2})
        with self.assertRaisesRegex(self.verifier.M9VerificationError, "unexpected chapter"):
            check(wrong_ch_cap, **common_kw)

        # MenuProc present without enabled Wait entry MUST fail closed
        no_wait_cap = {
            "gplayst+0x0e": 16,
            "sprocarray+0x0": menu_proc,
            "sprocarray+0x30": menu_def,
        }
        with self.assertRaisesRegex(self.verifier.M9VerificationError, "Wait entry expected MENU_ENABLED"):
            check(no_wait_cap, **common_kw)
        disabled_wait_cap = dict(valid_open_cap, **{"sprocarray+0xa9": 2})
        with self.assertRaisesRegex(self.verifier.M9VerificationError, "Wait entry expected MENU_ENABLED"):
            check(disabled_wait_cap, **common_kw)

        # Shop actually enabled in open menu MUST fail closed (low slot and high slots >= 32!)
        open_shop_cap = dict(
            valid_open_cap,
            **{
                "sprocarray+0xd8": menu_item_proc,
                "sprocarray+0x108": vendor_def,
                "sprocarray+0x115": 1,
            },
        )
        with self.assertRaisesRegex(self.verifier.M9VerificationError, "expected absent .* or MENU_NOTSHOWN"):
            check(open_shop_cap, **common_kw)

        # Review 6372207114 Finding 1 (4946671789): capture & search ALL 64 Proc slots (src/proc.c:13)!
        self.assertEqual(self.verifier.MAX_PROC_COUNT, 64)
        probe_addrs = {p["address"].lower() for p in self.verifier._build_menu_proc_probes()}
        for slot_idx in (0, 31, 32, 40, 63):
            base = slot_idx * 0x6C
            self.assertIn(f"sprocarray+0x{base:x}", probe_addrs)
            self.assertIn(f"sprocarray+0x{base + 0x30:x}", probe_addrs)
            self.assertIn(f"sprocarray+0x{base + 0x3d:x}", probe_addrs)

        # High-index enabled-shop negative controls (slot 40 Vendor & slot 63 Armory with menu + Wait in low slots)
        armory_def = 0x089E6BAC + 17 * 0x24
        for slot_idx, target_def, label in (
            (40, vendor_def, "CH-15 Vendor (high_slot_40)"),
            (63, armory_def, "CH-02 Armory (high_slot_63)"),
        ):
            base = slot_idx * 0x6C
            high_slot_enabled_cap = dict(
                valid_open_cap,
                **{
                    f"sprocarray+0x{base:x}": menu_item_proc,
                    f"sprocarray+0x{base + 0x30:x}": target_def,
                    f"sprocarray+0x{base + 0x3d:x}": 1,
                },
            )
            with self.assertRaisesRegex(self.verifier.M9VerificationError, "expected absent .* or MENU_NOTSHOWN"):
                check(
                    high_slot_enabled_cap,
                    **dict(common_kw, shop_cmd=label, shop_def_addr=target_def),
                )

            # Confirm high-index slot is genuinely inspected (MENU_NOTSHOWN=3 returned, not None)
            high_slot_notshown_cap = dict(
                valid_open_cap,
                **{
                    f"sprocarray+0x{base:x}": menu_item_proc,
                    f"sprocarray+0x{base + 0x30:x}": target_def,
                    f"sprocarray+0x{base + 0x3d:x}": 3,
                },
            )
            self.assertEqual(
                check(high_slot_notshown_cap, **dict(common_kw, shop_cmd=label, shop_def_addr=target_def)),
                3,
            )

    def test_m9_target_rom_emulator_difficulty_shops_nogrind_and_promotions(self) -> None:
        rom_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        elf_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        if not rom_path.is_file() or not elf_path.is_file():
            self.skipTest(f"primary release ROM not built at {rom_path}")
        res = self.verifier.check_m9_emulator(rom_path, elf_path, repo_root=REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        for ch_name in ("CH-00", "CH-13"):
            sc = res["difficulty_scaling"][ch_name]
            self.assertLess(sc["Easy"]["stat_sum"], sc["Normal"]["stat_sum"])
            self.assertLess(sc["Normal"]["stat_sum"], sc["Hard"]["stat_sum"])
        self.assertEqual(res["shop_gating"]["ch02_armory_closed"]["armory_availability"], 2)
        self.assertEqual(res["shop_gating"]["ch02_armory_open_central"]["armory_availability"], 1)
        self.assertEqual(res["shop_gating"]["ch09_vendor_unlock"]["pre_visit_vendor"], 2)
        self.assertEqual(res["shop_gating"]["ch09_vendor_unlock"]["post_visit_gold"], 2500)
        self.assertEqual(res["shop_gating"]["ch09_vendor_unlock"]["post_visit_vendor"], 1)
        self.assertEqual(res["shop_gating"]["ch15_vendor_med_full_open"]["vendor_availability"], 1)
        self.assertEqual(res["shop_gating"]["ch15_vendor_med_refuse_closed"]["vendor_availability"], 2)
        self.assertEqual(res["nogrind_story_and_gold"]["chapter_after"], 9)
        self.assertEqual(res["nogrind_story_and_gold"]["clear_delta"], 2000)
        self.assertEqual(res["promotion_usability"]["amelia_lv10_recruit_master_seal"]["char_id"], 0x12)
        self.assertEqual(res["promotion_usability"]["amelia_lv10_recruit_master_seal"]["use_availability"], 1)
        self.assertTrue(res["promotion_usability"]["amelia_lv10_recruit_master_seal"]["promo_proc_active"])
        self.assertEqual(res["promotion_usability"]["amelia_lv10_cav_f_knight_crest"]["char_id"], 0x12)
        self.assertEqual(res["promotion_usability"]["amelia_lv10_cav_f_knight_crest"]["use_availability"], 1)
        self.assertTrue(res["promotion_usability"]["amelia_lv10_cav_f_knight_crest"]["promo_proc_active"])
        self.assertEqual(res["promotion_usability"]["amelia_lv9_recruit_neg_control"]["char_id"], 0x12)
        self.assertEqual(res["promotion_usability"]["amelia_lv9_recruit_neg_control"]["use_availability"], 2)
        self.assertTrue(res["promotion_usability"]["amelia_lv9_recruit_neg_control"]["rejected"])
        self.assertEqual(res["promotion_usability"]["tethys_lv20_dancer_neg_control"]["char_id"], 0x15)
        self.assertEqual(res["promotion_usability"]["tethys_lv20_dancer_neg_control"]["class_id"], 0x4D)
        self.assertEqual(res["promotion_usability"]["tethys_lv20_dancer_neg_control"]["level"], 20)
        self.assertEqual(res["promotion_usability"]["tethys_lv20_dancer_neg_control"]["use_availability"], 2)
        self.assertTrue(res["promotion_usability"]["tethys_lv20_dancer_neg_control"]["rejected"])


if __name__ == "__main__":
    unittest.main()
