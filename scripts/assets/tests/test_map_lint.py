"""Unit and CLI integration tests for scripts/assets/map_lint.py (TC-ASSETS-MAP-LINT-001)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from scripts.assets import map_lint, tmx as tmx_adapter


ROOT = Path(__file__).resolve().parents[3]


def _read_mar_grid(path: Path, w: int, h: int) -> list[list[int]]:
    raw = path.read_bytes()
    return [[struct.unpack_from("<H", raw, 2 * (y * w + x))[0] >> 5 for x in range(w)] for y in range(h)]


def _write_mar_grid(path: Path, grid: list[list[int]]) -> None:
    h, w = len(grid), len(grid[0])
    buf = bytearray(2 * w * h)
    for y in range(h):
        for x in range(w):
            struct.pack_into("<H", buf, 2 * (y * w + x), grid[y][x] << 5)
    path.write_bytes(bytes(buf))


class MapQualityLintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rules_doc = map_lint.validate_and_load_rules(map_lint.DEFAULT_RULES_PATH)
        cls.ctx = map_lint.Fe8CorpusContext(ROOT, cls.rules_doc)
        cls.grado_rules_path = ROOT / "examples/restoration-of-grado/assets/map_rules.json"
        cls.grado_rules_doc = map_lint.validate_and_load_rules(cls.grado_rules_path)
        cls.grado_ctx = map_lint.Fe8CorpusContext(ROOT, cls.grado_rules_doc)

    def test_clean_maps_pass_check_mode_for_mar_and_tmx(self) -> None:
        ch06 = ROOT / "graphics/map/layout/grado/CH06.mar"
        ch02 = ROOT / "examples/restoration-of-grado/assets/maps/CH02.tmx"
        van_ch2 = ROOT / "assets/tmx/Ch2Map.tmx"
        rep06 = map_lint.lint_map(self.ctx, ch06, mode="check")
        rep02_grado = map_lint.lint_map(self.grado_ctx, ch02, mode="check")
        rep02_vanilla = map_lint.lint_map(self.ctx, ch02, mode="check")
        rep_van2 = map_lint.lint_map(self.ctx, van_ch2, mode="check", tileset=1)
        self.assertEqual(rep06.final_findings, [])
        self.assertEqual(rep02_grado.final_findings, [])
        # Negative control: default vanilla fe8_map_rules.json stays bound to vanilla TC5
        # and rejects Grado's project-scoped metatile 1020 Armory at CH02 (1, 10).
        self.assertTrue(
            any(f.x == 1 and f.y == 10 and f.metatile == 1020 for f in rep02_vanilla.final_findings),
            f"Vanilla fe8_map_rules.json must reject Grado TC5 metatile 1020: {rep02_vanilla.final_findings}",
        )
        # CLI --grado-all auto-selects Restoration of Grado's project ruleset and passes all 22 maps,
        # while standalone CLI check on CH02 without --grado-all / --rules stays on vanilla fe8_map_rules.json.
        cp_grado = subprocess.run(
            [sys.executable, "-m", "scripts.assets.map_lint", "--grado-all", "--check", "--json"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(cp_grado.returncode, 0, cp_grado.stderr + cp_grado.stdout)
        grado_payload = json.loads(cp_grado.stdout)
        self.assertEqual(Path(grado_payload["rules_path"]).resolve(), self.grado_rules_path.resolve())
        self.assertEqual(grado_payload["summary"]["maps_checked"], 22)
        self.assertEqual(grado_payload["summary"]["final_errors"], 0)
        cp_standalone = subprocess.run(
            [sys.executable, "-m", "scripts.assets.map_lint", str(ch02), "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(cp_standalone.returncode, 1, "Standalone CLI must default to vanilla fe8_map_rules.json")
        self.assertEqual(
            [f for f in rep_van2.final_findings if f.rule_id == "subtile-edge-compatibility"],
            [],
        )

    def test_dry_run_previews_repairs_without_modifying_disk_and_autofix_repairs_mar(self) -> None:
        src = ROOT / "graphics/map/layout/grado/CH06.mar"
        ch06_meta = json.loads((ROOT / "graphics/map/layout/grado/CH06.json").read_text(encoding="utf-8"))
        w, h = int(ch06_meta["width"]), int(ch06_meta["height"])
        self.assertEqual((w, h), (24, 16))
        grid = _read_mar_grid(src, w, h)
        # Inject 3 distinct defect classes on expanded TC2 CH06 (24x16):
        # 1. Chopped grass-to-stone fringe at (17, 0): 521 -> 516 (adjacent to lawn 128 at (16, 0))
        # 2. Orphan grass fringe at (10, 1): 516 -> 522 (no grass emitter on E)
        # 3. Unbacked west-shadow road at (11, 2): -> 422 (west neighbor is open road 516, not wall/fence)
        orig_17_0 = grid[0][17]
        orig_10_1 = grid[1][10]
        grid[0][17] = 516
        grid[1][10] = 522
        grid[2][11] = 422

        with tempfile.TemporaryDirectory() as tmp:
            bad_mar = Path(tmp) / "bad_ch06.mar"
            fixed_mar = Path(tmp) / "fixed_ch06.mar"
            _write_mar_grid(bad_mar, grid)
            before_bytes = bad_mar.read_bytes()

            # 1. check mode returns exit 1 and concrete suggestions
            cp_check = subprocess.run(
                [
                    sys.executable, "-m", "scripts.assets.map_lint",
                    str(bad_mar), "--width", str(w), "--height", str(h), "--tileset", "2",
                    "--mode", "check", "--json",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_check.returncode, 1, cp_check.stderr)
            check_json = json.loads(cp_check.stdout)
            self.assertGreaterEqual(check_json["summary"]["final_errors"], 3)
            findings = check_json["reports"][0]["final_findings"]
            self.assertTrue(any(f["x"] == 17 and f["y"] == 0 and orig_17_0 in f["suggested_replacements"] for f in findings))
            self.assertTrue(any(f["x"] == 10 and f["y"] == 1 and orig_10_1 in f["suggested_replacements"] for f in findings))
            self.assertTrue(any(f["x"] == 11 and f["y"] == 2 and f["rule_id"] == "directional-shadow-backing" for f in findings))

            # 2. dry-run computes fixes -> 0 residual errors WITHOUT mutating bad_mar
            cp_dry = subprocess.run(
                [
                    sys.executable, "-m", "scripts.assets.map_lint",
                    str(bad_mar), "--width", str(w), "--height", str(h), "--tileset", "2",
                    "--dry-run", "--json",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_dry.returncode, 0, cp_dry.stderr + cp_dry.stdout)
            self.assertEqual(bad_mar.read_bytes(), before_bytes, "dry-run must not mutate input map")
            dry_json = json.loads(cp_dry.stdout)
            self.assertEqual(dry_json["summary"]["final_errors"], 0)
            self.assertGreaterEqual(dry_json["summary"]["applied_fixes"], 2)
            self.assertTrue(all(ed["terrain_preserved"] for ed in dry_json["reports"][0]["applied_fixes"]))

            # 3. autofix writes repaired .mar and subsequent check passes with 0 errors
            cp_fix = subprocess.run(
                [
                    sys.executable, "-m", "scripts.assets.map_lint",
                    str(bad_mar), "--width", str(w), "--height", str(h), "--tileset", "2",
                    "--autofix", "--output", str(fixed_mar),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_fix.returncode, 0, cp_fix.stderr + cp_fix.stdout)
            self.assertTrue(fixed_mar.exists())
            repaired_grid = _read_mar_grid(fixed_mar, w, h)
            self.assertEqual(repaired_grid[0][17], orig_17_0)
            self.assertEqual(repaired_grid[1][10], orig_10_1)

            cp_recheck = subprocess.run(
                [
                    sys.executable, "-m", "scripts.assets.map_lint",
                    str(fixed_mar), "--width", str(w), "--height", str(h), "--tileset", "2",
                    "--check",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_recheck.returncode, 0, cp_recheck.stdout)

    def test_tc1_clearing_foothill_and_tmx_autofix_roundtrip(self) -> None:
        # 1. Expanded TC1 CH11 (26x17): inject unclosed clearing 70, canopy-shadow 161, and high-ID foothill seam 742->745
        src11 = ROOT / "graphics/map/layout/grado/CH11.mar"
        ch11_meta = json.loads((ROOT / "graphics/map/layout/grado/CH11.json").read_text(encoding="utf-8"))
        w11, h11 = int(ch11_meta["width"]), int(ch11_meta["height"])
        self.assertEqual((w11, h11), (26, 17))
        g11 = _read_mar_grid(src11, w11, h11)
        g11[0][6] = 70
        g11[0][7] = 161
        g11[10][0] = 742
        g11[10][1] = 745

        with tempfile.TemporaryDirectory() as tmp:
            bad11 = Path(tmp) / "CH11.mar"
            out11 = Path(tmp) / "CH11_fixed.mar"
            _write_mar_grid(bad11, g11)
            rep = map_lint.lint_map(self.ctx, bad11, mode="autofix", width=w11, height=h11, tileset=1, output_path=out11)
            self.assertGreaterEqual(rep.initial_error_count, 3)
            self.assertEqual(rep.final_error_count, 0, f"Residual: {rep.final_findings}")
            self.assertTrue(all(ed.terrain_preserved for ed in rep.applied_fixes))

            # 2. TMX round-trip on Grado Keep TC10 CH02.tmx: inject invalid TERRAIN_NONE (mt 0 -> gid 1)
            #    and verify autofix repairs it cleanly to valid TC10 tmx-safe-v1 output, plus check TC5 shadow rule directly.
            bad_tmx = Path(tmp) / "CH02_bad.tmx"
            fixed_tmx = Path(tmp) / "CH02_fixed.tmx"
            tmx_txt = (ROOT / "examples/restoration-of-grado/assets/maps/CH02.tmx").read_text(encoding="utf-8")
            tmx_txt = tmx_txt.replace("2061,", "1,", 1)
            bad_tmx.write_text(tmx_txt, encoding="utf-8")
            rep_tmx = map_lint.lint_map(self.grado_ctx, bad_tmx, mode="autofix", tileset=10, output_path=fixed_tmx)
            self.assertGreaterEqual(rep_tmx.initial_error_count, 1)
            self.assertEqual(rep_tmx.final_error_count, 0, f"Residual TMX: {rep_tmx.final_findings}")
            tw, th, tids = tmx_adapter.parse_tmx(fixed_tmx)
            self.assertEqual((tw, th, len(tids)), (16, 12, 192))
            # Also retain TC5 directional-shadow regression coverage on a minimal TC5 grid:
            f_tc5, _, _ = map_lint.evaluate_and_optionally_fix(self.ctx, "tc5_sh.mar", 5, [[821, 821], [821, 824]], apply_fixes=False)
            self.assertTrue(any(f.rule_id == "directional-shadow-backing" and f.metatile == 824 for f in f_tc5))

    def test_tc6_non_mutation_autofix_override_bounds_and_fail_closed_cli(self) -> None:
        # 1. TC6 oasis shoreline cut: verify check mode & autofix=false never mutate grid, while autofix records companion FixEdit
        tc6_grid = [
            [433, 660, 597, 433],
            [433, 692, 629, 433],
            [433, 813, 813, 433],
            [433, 305, 433, 433],
        ]
        snapshot = [r[:] for r in tc6_grid]
        f_chk, ed_chk, w_chk = map_lint.evaluate_and_optionally_fix(self.ctx, "tc6.mar", 6, tc6_grid, apply_fixes=False)
        self.assertEqual(w_chk, snapshot, "check mode must never mutate working grid")
        self.assertEqual(ed_chk, [])
        self.assertTrue(any(f.rule_id == "tc6-desert-green-sand-continuity" for f in f_chk))

        with tempfile.TemporaryDirectory() as tmp:
            tc6_mar = Path(tmp) / "tc6.mar"
            _write_mar_grid(tc6_mar, tc6_grid)
            orig_bytes = tc6_mar.read_bytes()

            # Override autofix=false on all rules -> --autofix --in-place must NOT mutate disk bytes
            no_fix_doc = json.loads(map_lint.DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
            for r in no_fix_doc["rules"]:
                r["autofix"] = False
            no_fix_ctx = map_lint.Fe8CorpusContext(ROOT, no_fix_doc)
            rep_nofix = map_lint.lint_map(
                no_fix_ctx, tc6_mar, mode="autofix", width=4, height=4, tileset=6, output_path=tc6_mar
            )
            self.assertEqual(rep_nofix.applied_fixes, [])
            self.assertEqual(tc6_mar.read_bytes(), orig_bytes)

            # With autofix=true, companion row y+2 edit (305 -> 273) is recorded in applied_fixes
            tc6_out = Path(tmp) / "tc6_fixed.mar"
            rep_fix = map_lint.lint_map(
                self.ctx, tc6_mar, mode="autofix", width=4, height=4, tileset=6, output_path=tc6_out
            )
            self.assertTrue(any((e.x, e.y) == (1, 3) and e.new_metatile == 273 for e in rep_fix.applied_fixes))

            # 2. Adjacent out-of-range metatiles (>= 1024) must not raise IndexError in check or autofix
            oor_grid = [[433, 1024, 1500], [433, 433, 433]]
            f_oor, _, _ = map_lint.evaluate_and_optionally_fix(self.ctx, "oor.mar", 6, oor_grid, apply_fixes=False)
            self.assertGreaterEqual(len(f_oor), 2)
            _, ed_oor, w_oor = map_lint.evaluate_and_optionally_fix(self.ctx, "oor.mar", 6, oor_grid, apply_fixes=True)
            self.assertEqual(len(ed_oor), 2)
            self.assertTrue(all(0 <= c < 1024 for row in w_oor for c in row))

            # 3. Fail-closed exit status 2 on invalid --tileset, --width 0, external CH06.mar without --tileset, and misaligned .mar/.tmx
            ext_ch06 = Path(tmp) / "CH06.mar"
            shutil.copy2(ROOT / "graphics/map/layout/grado/CH06.mar", ext_ch06)
            self.assertEqual(map_lint.main([str(ext_ch06), "--check"]), 2)
            self.assertEqual(map_lint.main([str(ext_ch06), "--width", "0", "--height", "12", "--tileset", "2", "--check"]), 2)
            self.assertEqual(map_lint.main([str(ext_ch06), "--width", "19", "--height", "12", "--tileset", "7", "--check"]), 2)

            mis_mar = Path(tmp) / "misaligned.mar"
            mis_mar.write_bytes(struct.pack("<4H", 66 << 5, (66 << 5) | 1, 66 << 5, 66 << 5))
            self.assertEqual(map_lint.main([str(mis_mar), "--width", "2", "--height", "2", "--tileset", "1", "--check"]), 2)

            bad_tilesets_rules = Path(tmp) / "bad_tilesets.json"
            bad_tilesets_rules.write_text(
                json.dumps({"version": 1, "tilesets": [], "rules": [{"id": "r1", "kind": "allowed_metatiles", "severity": "error"}]}),
                encoding="utf-8",
            )
            self.assertEqual(map_lint.main([str(tc6_mar), "--width", "4", "--height", "4", "--tileset", "6", "--rules", str(bad_tilesets_rules)]), 2)

            # 4. Malformed nested rules (non-dict disallowed_by_tileset, ragged valid_stamps) fail closed with exit 2
            for bad_rule in (
                {"id": "r1", "kind": "allowed_metatiles", "severity": "error", "disallowed_by_tileset": [1]},
                {"id": "r2", "kind": "closed_stamps", "severity": "error", "valid_stamps": [[[70, 71], [102]]]},
            ):
                p_bad = Path(tmp) / f"{bad_rule['id']}.json"
                p_bad.write_text(json.dumps({"version": 1, "rules": [bad_rule]}), encoding="utf-8")
                self.assertEqual(
                    map_lint.main([str(tc6_mar), "--width", "4", "--height", "4", "--tileset", "6", "--rules", str(p_bad)]),
                    2,
                )

            # 5. Empty TC6 TERRAIN_PLAINS whitelist prevents shoreline autofix from inserting forbidden plains tiles
            empty_pl6_doc = json.loads(map_lint.DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
            for r in empty_pl6_doc["rules"]:
                if r["id"] == "valid-metatile-and-allowed-palette":
                    r["allowed_terrain_whitelist_by_tileset"]["6"]["TERRAIN_PLAINS"] = []
            empty_pl6_ctx = map_lint.Fe8CorpusContext(ROOT, empty_pl6_doc)
            tc6_empty_out = Path(tmp) / "tc6_empty_wl.mar"
            rep_empty_wl = map_lint.lint_map(
                empty_pl6_ctx, tc6_mar, mode="autofix", width=4, height=4, tileset=6, output_path=tc6_empty_out
            )
            self.assertEqual(
                [e for e in rep_empty_wl.applied_fixes if empty_pl6_ctx.terrains[6][e.new_metatile] == "TERRAIN_PLAINS"],
                [],
            )

            # 6. Duplicate autofix destinations (same basename in --output-dir) fail closed before writing
            sub_a = Path(tmp) / "dir_a" / "dup.mar"
            sub_b = Path(tmp) / "dir_b" / "dup.mar"
            out_dup_dir = Path(tmp) / "out_dup"
            sub_a.parent.mkdir()
            sub_b.parent.mkdir()
            _write_mar_grid(sub_a, tc6_grid)
            _write_mar_grid(sub_b, tc6_grid)
            self.assertEqual(
                map_lint.main(
                    [
                        str(sub_a), str(sub_b),
                        "--width", "4", "--height", "4", "--tileset", "6",
                        "--autofix", "--output-dir", str(out_dup_dir),
                    ]
                ),
                2,
            )
            self.assertFalse((out_dup_dir / "dup.mar").exists())

            # 7. Input map exclusion from reference learning: an injected seam inside a corpus source path is caught
            fake_src = (Path(tmp) / "Ch2Map_mutated.tmx").resolve()
            mut_tmx = (ROOT / "assets/tmx/Ch2Map.tmx").read_text(encoding="utf-8")
            # Replace first cell (mt 917 -> mt 742 peak-foothill seam next to forest)
            first_comma = mut_tmx.index(",", mut_tmx.index("<data"))
            line_start = mut_tmx.rfind("\n", 0, first_comma) + 1
            mut_tmx = mut_tmx[:line_start] + str((742 << 2) + 1) + mut_tmx[first_comma:]
            fake_src.write_text(mut_tmx, encoding="utf-8")
            # Even if fake_src had been registered as a corpus source with a synthetic seam, linting fake_src excludes it
            w_m, h_m, r_m = tmx_adapter.parse_tmx(fake_src)
            g_m = [[r_m[y * w_m + x] >> 2 for x in range(w_m)] for y in range(h_m)]
            sh_m: set[tuple[object, object]] = set()
            sv_m: set[tuple[object, object]] = set()
            self.ctx._ingest_4bpp_grid_into(g_m, self.ctx.ot_bytes[1], self.ctx.masked_quads[1], sh_m, sv_m)
            self.ctx.corpus_sources.append((fake_src, sh_m, sv_m, set(), set()))
            try:
                rep_mut = map_lint.lint_map(self.ctx, fake_src, mode="check", tileset=1)
                self.assertTrue(
                    any(f.rule_id == "subtile-edge-compatibility" and f.x in (0, 1) and f.y in (0, 1) for f in rep_mut.final_findings),
                    f"Expected subtile seam on mutated corpus source, got {rep_mut.final_findings[:3]}",
                )
            finally:
                self.ctx.corpus_sources.pop()
                self.ctx._activate_corpus_excluding(None)

            # 8. Round-2 regressions:
            # - explicit JSON null container rejected with exit 2
            # - anti-phase half-edge cut [[232], [303]] detected on TC6
            # - disallowed replacement_overrides target falls back instead of inserting forbidden metatile
            # - damaged walls are non-autofixing by default
            null_rules = Path(tmp) / "null_container.json"
            null_rules.write_text(
                json.dumps({"version": 1, "rules": [{"id": "r_null", "kind": "allowed_metatiles", "severity": "error", "disallowed_by_tileset": None}]}),
                encoding="utf-8",
            )
            self.assertEqual(
                map_lint.main([str(tc6_mar), "--width", "4", "--height", "4", "--tileset", "6", "--rules", str(null_rules)]),
                2,
            )

            f_half, _, _ = map_lint.evaluate_and_optionally_fix(self.ctx, "half.mar", 6, [[232], [303]], apply_fixes=False)
            self.assertTrue(
                any(f.rule_id == "tc6-desert-green-sand-continuity" for f in f_half),
                f"Expected anti-phase half-edge cut on [[232], [303]], got {f_half}",
            )

            ov_doc = json.loads(map_lint.DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
            for r in ov_doc["rules"]:
                if r["id"] == "valid-metatile-and-allowed-palette":
                    r["disallowed_by_tileset"]["5"].append(664)
            ov_ctx = map_lint.Fe8CorpusContext(ROOT, ov_doc)
            f_ov, ed_ov, _ = map_lint.evaluate_and_optionally_fix(ov_ctx, "ov.mar", 5, [[665, 668]], apply_fixes=True)
            self.assertTrue(all(664 not in f.suggested_replacements for f in f_ov))
            self.assertTrue(all(e.new_metatile != 664 for e in ed_ov))

            _, ed_dmg, _ = map_lint.evaluate_and_optionally_fix(self.ctx, "dmg.mar", 5, [[588]], apply_fixes=True)
            self.assertEqual([e for e in ed_dmg if e.rule_id == "no-unscripted-damaged-walls"], [])

            # 9. Unified-predicate redesign regressions:
            # - TERRAIN_NONE rejected by is_mt_permitted
            # - allowed_h_pairs_by_tileset / allowed_v_pairs_by_tileset honored in suggest_candidates
            # - non-plains lateral TC6 cut [[433, 660]] reported even without safe auto-replacement
            self.assertFalse(self.ctx.is_mt_permitted(6, 0))
            f_lat, _, _ = map_lint.evaluate_and_optionally_fix(self.ctx, "lat.mar", 6, [[433, 660]], apply_fixes=False)
            self.assertTrue(any(f.rule_id == "tc6-desert-green-sand-continuity" for f in f_lat))

            pair_doc = json.loads(map_lint.DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
            for r in pair_doc["rules"]:
                if r["id"] == "subtile-edge-compatibility":
                    r.setdefault("allowed_h_pairs_by_tileset", {}).setdefault("2", []).append([522, 516])
            pair_ctx = map_lint.Fe8CorpusContext(ROOT, pair_doc)
            self.assertIn(516, pair_ctx.suggest_candidates(2, [[522, 521]], 1, 0, "TERRAIN_ROAD", limit=1024))

            # 10. Round-4 regressions:
            # - unhashable kind ([] / {}) fails closed with exit 2
            # - malformed .mar sidecar JSON (missing/null width) fails closed with exit 2
            # - anim_png: null skips stock animation overlay cleanly
            # - disabling tc6_green_sand_cut disables green-share candidate rejection
            bad_kind_p = Path(tmp) / "bad_kind_list.json"
            bad_kind_p.write_text(json.dumps({"version": 1, "rules": [{"id": "rk", "kind": [], "severity": "error"}]}), encoding="utf-8")
            self.assertEqual(map_lint.main([str(tc6_mar), "--width", "4", "--height", "4", "--tileset", "6", "--rules", str(bad_kind_p)]), 2)

            side_mar = Path(tmp) / "sidecar_bad.mar"
            _write_mar_grid(side_mar, [[66, 66], [66, 66]])
            side_mar.with_suffix(".json").write_text(json.dumps({"width": None}), encoding="utf-8")
            self.assertEqual(map_lint.main([str(side_mar), "--tileset", "1", "--check"]), 2)

            no_cont_doc = json.loads(map_lint.DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
            no_cont_doc["tilesets"]["6"]["anim_png"] = None
            for r in no_cont_doc["rules"]:
                if r["id"] == "tc6-desert-green-sand-continuity":
                    r["enabled"] = False
                elif r["id"] == "valid-metatile-and-allowed-palette":
                    r["allowed_terrain_whitelist_by_tileset"]["6"]["TERRAIN_PLAINS"] = [303]
                elif r["id"] == "subtile-edge-compatibility":
                    r.setdefault("allowed_v_pairs_by_tileset", {}).setdefault("6", []).extend([[433, 66], [433, 303]])
            no_cont_ctx = map_lint.Fe8CorpusContext(ROOT, no_cont_doc)
            _ = no_cont_ctx.tc6_half_edges_green_share(660)
            self.assertIn(303, no_cont_ctx.suggest_candidates(6, [[433], [66]], 0, 1, "TERRAIN_PLAINS", limit=16))

            # 11. Round-5 regressions:
            # - invalid UTF-8 rules file returns exit 2
            # - omitted natural_terrains on tc6_green_sand_cut uses DEFAULT_TC6_NATURAL_TERRAINS
            # - per-rule subtile_edges scoping prevents a warning rule's allowed pair from suppressing a strict error rule
            bad_utf8_rules = Path(tmp) / "bad_utf8.json"
            bad_utf8_rules.write_bytes(b"\xff\xfe{}")
            self.assertEqual(map_lint.main([str(tc6_mar), "--width", "4", "--height", "4", "--tileset", "6", "--rules", str(bad_utf8_rules)]), 2)

            omit_nat_doc = {
                "version": 1,
                "tilesets": self.rules_doc["tilesets"],
                "rules": [{"id": "tc6-omit-nat", "kind": "tc6_green_sand_cut", "severity": "error"}],
            }
            omit_nat_ctx = map_lint.Fe8CorpusContext(ROOT, omit_nat_doc)
            f_omit, _, _ = map_lint.evaluate_and_optionally_fix(omit_nat_ctx, "omit.mar", 6, [[232], [303]], apply_fixes=False)
            self.assertTrue(any(f.rule_id == "tc6-omit-nat" for f in f_omit))

            scoped_doc = {
                "version": 1,
                "tilesets": self.rules_doc["tilesets"],
                "rules": [
                    {"id": "strict-sub", "kind": "subtile_edges", "severity": "error"},
                    {
                        "id": "lenient-warn",
                        "kind": "subtile_edges",
                        "severity": "warning",
                        "allowed_h_pairs_by_tileset": {"2": [[522, 516]]},
                    },
                ],
            }
            scoped_ctx = map_lint.Fe8CorpusContext(ROOT, scoped_doc)
            f_scoped, _, _ = map_lint.evaluate_and_optionally_fix(scoped_ctx, "scoped.mar", 2, [[522, 516]], apply_fixes=False)
            self.assertTrue(any(f.rule_id == "strict-sub" and f.severity == "error" for f in f_scoped))
            self.assertNotIn(516, scoped_ctx.suggest_candidates(2, [[522, 521]], 1, 0, "TERRAIN_ROAD", limit=1024))

            # 12. Round-6 regressions:
            # - TC4-only ruleset builds TC1 meadow reference sets without requiring tileset "1"
            # - unscoped tc6_green_sand_cut / tc2_grass_halo rules safely skip non-matching tilesets
            tc4_only_doc = {
                "version": 1,
                "tilesets": {"4": self.rules_doc["tilesets"]["4"]},
                "rules": [{"id": "sub4", "kind": "subtile_edges", "severity": "error"}],
            }
            tc4_ctx = map_lint.Fe8CorpusContext(ROOT, tc4_only_doc)
            f_tc4, _, _ = map_lint.evaluate_and_optionally_fix(tc4_ctx, "tc4.mar", 4, [[99, 99], [99, 99]], apply_fixes=False)
            self.assertEqual(f_tc4, [])

            tc1_only_unscoped = {
                "version": 1,
                "tilesets": {"1": self.rules_doc["tilesets"]["1"]},
                "rules": [
                    {"id": "unscoped-tc6", "kind": "tc6_green_sand_cut", "severity": "error"},
                    {"id": "unscoped-tc2", "kind": "tc2_grass_halo", "severity": "error"},
                ],
            }
            tc1_unscoped_ctx = map_lint.Fe8CorpusContext(ROOT, tc1_only_unscoped)
            f_unscoped, _, _ = map_lint.evaluate_and_optionally_fix(tc1_unscoped_ctx, "tc1.mar", 1, [[66]], apply_fixes=False)
            self.assertEqual(f_unscoped, [])

            # 13. Cross-format autofix (.mar -> .tmx and .tmx -> .mar) and invalid output extension exit 2
            mar_to_tmx = Path(tmp) / "converted.tmx"
            map_lint.lint_map(self.ctx, tc6_mar, mode="autofix", width=4, height=4, tileset=6, output_path=mar_to_tmx)
            cw, ch, c_ids = tmx_adapter.parse_tmx(mar_to_tmx)
            self.assertEqual((cw, ch, len(c_ids)), (4, 4, 16))

            tmx_to_mar = Path(tmp) / "converted_back.mar"
            map_lint.lint_map(self.ctx, mar_to_tmx, mode="autofix", tileset=6, output_path=tmx_to_mar)
            self.assertEqual(len(tmx_to_mar.read_bytes()), 32)

            self.assertEqual(
                map_lint.main([str(tc6_mar), "--width", "4", "--height", "4", "--tileset", "6", "--autofix", "--output", str(Path(tmp) / "bad.bin")]),
                2,
            )

            # 14. TMX 255-tile dimension limit enforced before writing (256x1 fails with exit 2)
            wide_mar = Path(tmp) / "wide256.mar"
            _write_mar_grid(wide_mar, [[66] * 256])
            wide_tmx = Path(tmp) / "wide256.tmx"
            self.assertEqual(
                map_lint.main([str(wide_mar), "--width", "256", "--height", "1", "--tileset", "1", "--autofix", "--output", str(wide_tmx)]),
                2,
            )
            self.assertFalse(wide_tmx.exists())

            # 15. suggest_candidates enforces active directional_shadows, tc2_grass_halo, and closed_stamps rules
            cands_tc2_road = self.ctx.suggest_candidates(2, [[128, 0]], 1, 0, "TERRAIN_ROAD", limit=64)
            self.assertIn(521, cands_tc2_road)
            self.assertNotIn(422, cands_tc2_road)
            self.assertNotIn(516, cands_tc2_road)
            cands_tc1_open = self.ctx.suggest_candidates(1, [[99, 0], [99, 99]], 1, 0, "TERRAIN_PLAINS", limit=128)
            self.assertNotIn(70, cands_tc1_open)

            # 16. Non-tile-aligned PNG dimensions fail closed with exit status 2
            from PIL import Image as PilImage
            bad_png = Path(tmp) / "unaligned.png"
            PilImage.new("L", (10, 8), 0).save(bad_png)
            bad_png_rules = Path(tmp) / "bad_png_rules.json"
            bad_png_doc = {
                "version": 1,
                "tilesets": {
                    "1": {
                        "object_type_png": str(bad_png),
                        "tile_config_asm": "graphics/map/TileConfiguration1.S",
                    }
                },
                "rules": [{"id": "r_png", "kind": "allowed_metatiles", "severity": "error"}],
            }
            bad_png_rules.write_text(json.dumps(bad_png_doc), encoding="utf-8")
            self.assertEqual(
                map_lint.main([str(wide_mar), "--width", "256", "--height", "1", "--tileset", "1", "--rules", str(bad_png_rules)]),
                2,
            )

            # 17. Shared landmark/throne-halo subtile exemption between validation and candidate selection
            throne_mt = next(i for i, tr in enumerate(self.ctx.terrains[3]) if tr == "TERRAIN_THRONE")
            throne_grid = [[459, 0], [459, throne_mt]]
            self.assertTrue(self.ctx.suggest_candidates(3, throne_grid, 1, 0, "TERRAIN_FLOOR_REGULAR", limit=16))

    def test_custom_rules_severity_warning_vs_error_and_schema_validation(self) -> None:
        # Inject TERRAIN_WALL_DAMAGED (mt 263 in TC10) on CH00.mar
        src00 = ROOT / "graphics/map/layout/grado/CH00.mar"
        w0, h0 = 16, 12
        g0 = _read_mar_grid(src00, w0, h0)
        damaged_mt = next(i for i, tr in enumerate(self.ctx.terrains[10]) if tr == "TERRAIN_WALL_DAMAGED")
        g0[0][2] = damaged_mt

        with tempfile.TemporaryDirectory() as tmp:
            bad00 = Path(tmp) / "ch00_damaged.mar"
            _write_mar_grid(bad00, g0)

            # Default rules: no-unscripted-damaged-walls is "warning" -> exit 0 without --fail-on-warning, exit 1 with --fail-on-warning
            # Disable subtile-edge-compatibility in a custom ruleset to isolate the warning behavior cleanly
            warn_rules = json.loads(map_lint.DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
            for r in warn_rules["rules"]:
                if r["id"] == "subtile-edge-compatibility":
                    r["enabled"] = False
            warn_rules_path = Path(tmp) / "warn_rules.json"
            warn_rules_path.write_text(json.dumps(warn_rules), encoding="utf-8")

            cp_warn_ok = subprocess.run(
                [
                    sys.executable, "-m", "scripts.assets.map_lint",
                    str(bad00), "--width", str(w0), "--height", str(h0), "--tileset", "10",
                    "--rules", str(warn_rules_path), "--check", "--json",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_warn_ok.returncode, 0, cp_warn_ok.stdout)
            res_w = json.loads(cp_warn_ok.stdout)
            self.assertEqual(res_w["summary"]["final_errors"], 0)
            self.assertEqual(res_w["summary"]["final_warnings"], 1)

            cp_warn_fail = subprocess.run(
                [
                    sys.executable, "-m", "scripts.assets.map_lint",
                    str(bad00), "--width", str(w0), "--height", str(h0), "--tileset", "10",
                    "--rules", str(warn_rules_path), "--check", "--fail-on-warning",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_warn_fail.returncode, 1)

            # Promote no-unscripted-damaged-walls severity to "error" -> exit 1 even without --fail-on-warning
            for r in warn_rules["rules"]:
                if r["id"] == "no-unscripted-damaged-walls":
                    r["severity"] = "error"
            err_rules_path = Path(tmp) / "err_rules.json"
            err_rules_path.write_text(json.dumps(warn_rules), encoding="utf-8")
            cp_err = subprocess.run(
                [
                    sys.executable, "-m", "scripts.assets.map_lint",
                    str(bad00), "--width", str(w0), "--height", str(h0), "--tileset", "10",
                    "--rules", str(err_rules_path), "--check", "--json",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_err.returncode, 1)
            res_err = json.loads(cp_err.stdout)
            self.assertEqual(res_err["summary"]["final_errors"], 1)
            self.assertEqual(res_err["summary"]["final_warnings"], 0)
            self.assertTrue(
                any(f["rule_id"] == "no-unscripted-damaged-walls" for f in res_err["reports"][0]["initial_findings"])
            )

            # TC10 directional-shadow-backing: clean CH00 passes; unbacked 416 (west shadow) & 418 (north shadow)
            # on open floor fail production map_lint --check and autofix cleanly to floor 417.
            bad_shadow = Path(tmp) / "ch00_unbacked_shadow.mar"
            g_sh = _read_mar_grid(src00, w0, h0)
            g_sh[5][3] = 416  # open floor to the west at (2,5)
            g_sh[6][4] = 418  # open floor to the north at (4,5)
            _write_mar_grid(bad_shadow, g_sh)
            cp_sh = subprocess.run(
                [
                    sys.executable, "-m", "scripts.assets.map_lint",
                    str(bad_shadow), "--width", str(w0), "--height", str(h0), "--tileset", "10",
                    "--check", "--json",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_sh.returncode, 1)
            sh_findings = json.loads(cp_sh.stdout)["reports"][0]["initial_findings"]
            self.assertTrue(
                any(f["rule_id"] == "directional-shadow-backing" and f["x"] == 3 and f["y"] == 5 for f in sh_findings),
                f"Expected unbacked west shadow 416 finding at (3,5), got {sh_findings}",
            )
            self.assertTrue(
                any(f["rule_id"] == "directional-shadow-backing" and f["x"] == 4 and f["y"] == 6 for f in sh_findings),
                f"Expected unbacked north shadow 418 finding at (4,6), got {sh_findings}",
            )
            fixed_shadow = Path(tmp) / "ch00_fixed_shadow.mar"
            cp_sh_fix = subprocess.run(
                [
                    sys.executable, "-m", "scripts.assets.map_lint",
                    str(bad_shadow), "--width", str(w0), "--height", str(h0), "--tileset", "10",
                    "--autofix", "--output", str(fixed_shadow), "--json",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_sh_fix.returncode, 0, cp_sh_fix.stdout + cp_sh_fix.stderr)
            self.assertEqual(json.loads(cp_sh_fix.stdout)["summary"]["final_errors"], 0)
            repaired_words = struct.unpack(f"<{w0 * h0}H", fixed_shadow.read_bytes())
            self.assertEqual(repaired_words[5 * w0 + 3] >> 5, 417)
            self.assertEqual(repaired_words[6 * w0 + 4] >> 5, 417)

            # Malformed ruleset fails closed with exit code 2
            bad_rules_path = Path(tmp) / "bad_rules.json"
            bad_rules_path.write_text(json.dumps({"version": 1, "rules": [{"id": "x", "kind": "unknown", "severity": "error"}]}), encoding="utf-8")
            cp_bad = subprocess.run(
                [
                    sys.executable, "-m", "scripts.assets.map_lint",
                    str(bad00), "--width", str(w0), "--height", str(h0), "--tileset", "10",
                    "--rules", str(bad_rules_path), "--check",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cp_bad.returncode, 2)

    def test_clean_checkout_opens_only_tracked_repository_assets(self) -> None:
        tracked = {
            (ROOT / p).resolve()
            for p in subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
            if p.strip()
        }
        untracked_opens: list[str] = []

        def _hook(event: str, args: tuple[object, ...]) -> None:
            if event == "open" and args and isinstance(args[0], (str, Path)):
                p = Path(args[0])
                p = (ROOT / p).resolve() if not p.is_absolute() else p.resolve()
                try:
                    rel = p.relative_to(ROOT)
                except ValueError:
                    return
                if rel.parts and rel.parts[0] in ("graphics", "src", "examples", "include", "assets", "build"):
                    if p not in tracked:
                        untracked_opens.append(str(rel))

        sys.addaudithook(_hook)
        fresh_ctx = map_lint.Fe8CorpusContext(ROOT, self.rules_doc)
        rep = map_lint.lint_map(fresh_ctx, ROOT / "graphics/map/layout/grado/CH06.mar", mode="check")
        _ = fresh_ctx.tc6_edges_green_share(198)
        self.assertEqual(rep.final_findings, [])
        self.assertEqual(untracked_opens, [])


if __name__ == "__main__":
    unittest.main()
