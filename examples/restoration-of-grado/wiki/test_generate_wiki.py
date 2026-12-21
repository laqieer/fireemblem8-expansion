"""Focused behavioral and structural tests for Restoration of Grado trilingual wiki generation (TC-GRADO-WIKI-001)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[3]
WIKI_DIR = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(WIKI_DIR) not in sys.path:
    sys.path.insert(0, str(WIKI_DIR))

import data_loader  # noqa: E402
import generate_wiki  # noqa: E402
import render_maps  # noqa: E402


class TestGradoTrilingualWiki(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.game = data_loader.load_game_data(REPO_ROOT)
        cls.pages = generate_wiki.build_all_pages(cls.game)

    def test_exact_page_count_and_validation_clean(self) -> None:
        # Home + _Sidebar + 3 locales * (1 portal + 22 chapters + 12 data/guide pages) = 107
        self.assertEqual(len(self.pages), 107)
        errors = generate_wiki.validate_pages(self.pages, self.game)
        self.assertEqual(errors, [])

    def test_deterministic_regeneration(self) -> None:
        second = generate_wiki.build_all_pages(self.game)
        self.assertEqual(self.pages, second)

    def test_cli_write_and_validate_in_temp_dir(self) -> None:
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            rc = generate_wiki.main(["--repo-root", str(REPO_ROOT), "--out-dir", str(out_dir), "--validate"])
            self.assertEqual(rc, 0)
            written = sorted(p.name for p in out_dir.glob("*.md"))
            self.assertEqual(len(written), 107)
            self.assertIn("Home.md", written)
            self.assertIn("_Sidebar.md", written)
            for slug in ("ZH", "EN", "JA"):
                self.assertIn(f"Restoration-of-Grado-{slug}.md", written)
                self.assertIn(f"Restoration-of-Grado-{slug}-Differences.md", written)
                self.assertIn(f"Restoration-of-Grado-{slug}-Ch00.md", written)
                self.assertIn(f"Restoration-of-Grado-{slug}-ChFinal.md", written)
            # Verify all 22 rendered Live Game Map PNGs exist and have exact expected pixel dimensions
            map_pngs = sorted((out_dir / "images/maps").glob("*.png"))
            self.assertEqual(len(map_pngs), 22)
            for ch in self.game.chapters:
                png_path = out_dir / "images/maps" / f"{ch.key}.png"
                self.assertTrue(png_path.is_file(), f"Missing rendered map {png_path}")
                with Image.open(png_path) as im:
                    exp_w = render_maps.MARGIN_LEFT + ch.width * render_maps.TILE_PX + render_maps.MARGIN_RIGHT
                    exp_h = render_maps.MARGIN_TOP + ch.height * render_maps.TILE_PX + render_maps.MARGIN_BOTTOM
                    self.assertEqual(im.size, (exp_w, exp_h))
                    self.assertEqual(im.mode, "RGB")

    def test_game_data_parity_across_all_three_locales(self) -> None:
        # Verify key playable stats, bosses, shops, gaiden unlocks, and 4 national endings across zh-Hans/en/ja
        self.assertEqual(len(self.game.playable), 26)
        self.assertEqual(len(self.game.chapters), 22)
        self.assertEqual(sum(len(c.shops) for c in self.game.chapters), 7)

        amelia = self.game.playable_by_slug["AMELIA"]
        self.assertEqual(amelia.base_stats["hp"], 20)
        self.assertEqual(amelia.base_stats["pow"], 7)
        self.assertEqual(sum(amelia.growths.values()), 335)

        tana = self.game.playable_by_slug["TANA"]
        self.assertEqual(tana.join_class, "CLASS_FALCON_KNIGHT")
        self.assertEqual(tana.weapon_ranks["ITYPE_LANCE"], "WPN_EXP_A")

        larachel = self.game.playable_by_slug["LARACHEL"]
        self.assertEqual(larachel.join_class, "CLASS_VALKYRIE")
        self.assertEqual(larachel.weapon_ranks["ITYPE_STAFF"], "WPN_EXP_C")

        for loc, slug in (("zh-Hans", "ZH"), ("en", "EN"), ("ja", "JA")):
            stats_md = self.pages[f"Restoration-of-Grado-{slug}-Characters-Stats.md"]
            self.assertIn(amelia.names[loc], stats_md)
            self.assertIn("| 20 | 7 | 7 | 8 | 8 | 5 | 4 | 7 | 4 |", stats_md)

            ch05_md = self.pages[f"Restoration-of-Grado-{slug}-Ch05.md"]
            self.assertIn("(8, 2)", ch05_md)
            self.assertIn("GRADO_FLAG_CH05X_OPEN", ch05_md)

            ch17_md = self.pages[f"Restoration-of-Grado-{slug}-Ch17.md"]
            self.assertIn("(10, 2)", ch17_md)
            self.assertIn("GRADO_FLAG_CH18X_OPEN", ch17_md)

            choices_md = self.pages[f"Restoration-of-Grado-{slug}-Choices-Endings.md"]
            for d in ("CENTRAL", "AUTONOMY", "FOREIGN", "RECKONING"):
                self.assertIn(f"STATE-DIRECTION = {d}", choices_md)

    def test_live_maps_area_events_reinforcement_tables_and_differences(self) -> None:
        for loc, slug in (("zh-Hans", "ZH"), ("en", "EN"), ("ja", "JA")):
            # Every chapter has Live Game Map PNG BEFORE Tactical Terrain Map and unit index columns
            for ch in self.game.chapters:
                md = self.pages[f"Restoration-of-Grado-{slug}-{ch.slug}.md"]
                img_pos = md.find(f"images/maps/{ch.key}.png")
                tact_pos = md.find("```text\n")
                self.assertGreater(img_pos, 0, f"{ch.key} missing Live Game Map image in {slug}")
                self.assertGreater(tact_pos, img_pos, f"{ch.key} Live Game Map must precede Tactical Terrain Map in {slug}")
                self.assertIn("**`P1`**", md)
                self.assertIn("**`E1`**", md)

            # Ch.00 has Area A (3x2) and Wave 1/2 Reinforcement tables (R1..)
            ch00_md = self.pages[f"Restoration-of-Grado-{slug}-Ch00.md"]
            self.assertIn("**`A`**", ch00_md)
            self.assertIn("(3, 3)–(5, 4)", ch00_md)
            self.assertIn("**`R1`**", ch00_md)

            # Ch.02 initial Enemy Roster includes Wavering Garrison (5 Easy, 9 Normal) + Reinforcement tables
            ch02_md = self.pages[f"Restoration-of-Grado-{slug}-Ch02.md"]
            self.assertIn("**`E9`**", ch02_md)  # 2 wavering + 7 normal = 9 initial enemies
            self.assertIn("**5**", ch02_md)     # 2 wavering + 3 easy = 5 easy enemies
            self.assertIn("**`R1`**", ch02_md)

            # Ch.03 includes dynamic Turn 3/5/7 Reinforcement tables, Area A banner, and 7 Easy enemies
            ch03_md = self.pages[f"Restoration-of-Grado-{slug}-Ch03.md"]
            self.assertIn("**`A`**", ch03_md)
            self.assertIn("**7**", ch03_md)     # 3 wavering + 4 easy = 7 easy enemies
            self.assertIn("**`R1`**", ch03_md)

            # Ch.11 resolves GRADO_CH11_DELIVERY_X1..Y2 -> Area A (17, 5)–(19, 7)
            ch11_md = self.pages[f"Restoration-of-Grado-{slug}-Ch11.md"]
            self.assertIn("(17, 5)–(19, 7)", ch11_md)

            # Ch.18x marks all 5 memory areas A..E
            ch18x_md = self.pages[f"Restoration-of-Grado-{slug}-Ch18x.md"]
            for ltr in ("A", "B", "C", "D", "E"):
                self.assertIn(f"**`{ltr}`**", ch18x_md)

            # Differences page + Portal highlight cover Amelia/Duessel rebalance, 8 original characters, & Epoch 256
            diff_md = self.pages[f"Restoration-of-Grado-{slug}-Differences.md"]
            self.assertIn("CA_LORD", diff_md)
            self.assertIn("395%", diff_md)
            self.assertIn("Epoch 256", diff_md)
            self.assertIn("CHARACTER_GILLIAM", diff_md)
            portal_md = self.pages[f"Restoration-of-Grado-{slug}.md"]
            self.assertIn(f"Restoration-of-Grado-{slug}-Differences", portal_md)

    def test_tactical_map_dimensions_match_live_maps(self) -> None:
        for ch in self.game.chapters:
            md = self.pages[f"Restoration-of-Grado-EN-{ch.slug}.md"]
            border = "+" + "-" * ch.width + "+"
            self.assertIn(border, md)
            self.assertIn(f"`{ch.width} × {ch.height}`", md)

    def test_dynamic_staff_ranges_and_mechanics_accuracy(self) -> None:
        # Physic/status staves must show dynamic Mag/2 range, never "1–0"; Latona shows full-map range.
        for slug, dyn_lbl, all_lbl in (
            ("ZH", "1–max(5, 魔÷2)", "全图"),
            ("EN", "1–max(5, Mag/2)", "All"),
            ("JA", "1–max(5, 魔力÷2)", "全体"),
        ):
            items_md = self.pages[f"Restoration-of-Grado-{slug}-Items.md"]
            self.assertNotIn("| 1–0 |", items_md)
            self.assertIn(f"| {dyn_lbl} |", items_md)
            self.assertIn(f"| {all_lbl} |", items_md)

            # Sure Shot must not claim a 1.5x damage multiplier
            mech_md = self.pages[f"Restoration-of-Grado-{slug}-Mechanics.md"]
            self.assertNotIn("×1.5", mech_md)

            # Ch.17: 3,000G belongs to Master Seal chest (16, 11), not Garm chest (3, 2); Gleipnir has no monster eff
            ch17_md = self.pages[f"Restoration-of-Grado-{slug}-Ch17.md"]
            self.assertIn("(16, 11)", ch17_md)
            for line in ch17_md.splitlines():
                if "`(3, 2)`" in line:
                    self.assertNotIn("3,000G", line)
                if "`(16, 11)`" in line:
                    self.assertIn("3,000G", line)
                if "Gleipnir" in line or "格莱普尼尔" in line or "グレイプニル" in line:
                    self.assertNotIn("Monster-effective", line)
                    self.assertNotIn("魔物特效", line)
                    self.assertNotIn("魔物特効", line)

            # Amelia expected-stats must include all 4 Trainee->T1->T2 promotion routes (incl. Knight -> Great Knight)
            growths_md = self.pages[f"Restoration-of-Grado-{slug}-Characters-Growths.md"]
            amelia_promo_rows = [ln for ln in growths_md.splitlines() if "(10/20/20)" in ln]
            self.assertEqual(len(amelia_promo_rows), 4, f"Expected 4 Amelia promotion rows in {slug}")

            # Support turns must respect FE8 rank-cap & post-conversation 81/161 bumps (25/+15 -> 4/10/16)
            sup_md = self.pages[f"Restoration-of-Grado-{slug}-Supports.md"]
            self.assertIn("| 25 | +15 | 4 / 10 / 16 |", sup_md)
            self.assertNotIn("| 25 | +15 | 4 / 9 / 15 |", sup_md)

            # Ch.16 retained research spawns Shadowshot Gorgon at (16, 8)
            ch16_md = self.pages[f"Restoration-of-Grado-{slug}-Ch16.md"]
            self.assertIn("(16, 8)", ch16_md)

    def test_negative_controls_fail_loudly(self) -> None:
        # 1. Broken internal wiki links AND broken same-page / cross-page fragment links
        mut_link = dict(self.pages)
        mut_link["Restoration-of-Grado-EN.md"] += "\n[Broken](Does-Not-Exist-Page)\n"
        errs = generate_wiki.validate_pages(mut_link, self.game)
        self.assertTrue(any("broken internal link" in e for e in errs))

        mut_same_frag = dict(self.pages)
        mut_same_frag["Restoration-of-Grado-EN.md"] += "\n[Broken](#missing-heading)\n"
        errs = generate_wiki.validate_pages(mut_same_frag, self.game)
        self.assertTrue(any("broken fragment link" in e for e in errs))

        mut_cross_frag = dict(self.pages)
        mut_cross_frag["Restoration-of-Grado-EN.md"] += "\n[Broken](Restoration-of-Grado-EN-Items#missing-heading)\n"
        errs = generate_wiki.validate_pages(mut_cross_frag, self.game)
        self.assertTrue(any("broken fragment link" in e for e in errs))

        # Positive control: valid same-page & cross-page fragment links must pass
        mut_ok_frag = dict(self.pages)
        mut_ok_frag["Restoration-of-Grado-EN.md"] += "\n[Overview](#game-overview) [Swords](Restoration-of-Grado-EN-Items#swords)\n"
        self.assertEqual(generate_wiki.validate_pages(mut_ok_frag, self.game), [])

        # 2. Missing counterpart pages (including parity-checked pages!) must report errors, never raise KeyError
        for deleted_fn in (
            "Restoration-of-Grado-JA-Items.md",
            "Restoration-of-Grado-EN-Characters-Stats.md",
            "Restoration-of-Grado-EN.md",
            "Restoration-of-Grado-ZH-Shops-Chests.md",
            "Restoration-of-Grado-JA-Supports.md",
        ):
            mut_missing = dict(self.pages)
            del mut_missing[deleted_fn]
            errs = generate_wiki.validate_pages(mut_missing, self.game)
            self.assertTrue(any(deleted_fn[:-3] in e for e in errs), f"Expected diagnostic for missing {deleted_fn}")

        # 3. Unexpected CJK leakage on English pages, INCLUDING Restoration-of-Grado-EN-Play-Guide.md
        for target_fn in ("Restoration-of-Grado-EN-Ch00.md", "Restoration-of-Grado-EN-Play-Guide.md"):
            mut_leak = dict(self.pages)
            mut_leak[target_fn] += "\n| `开场` | leaked |\n"
            errs = generate_wiki.validate_pages(mut_leak, self.game)
            self.assertTrue(any("unexpected CJK text" in e for e in errs), f"Expected leakage error on {target_fn}")

        # 5. Unexpected / missing image link fails validation
        mut_img = dict(self.pages)
        mut_img["Restoration-of-Grado-EN-Ch00.md"] += "\n![Bad](images/maps/NO_SUCH_MAP.png)\n"
        errs = generate_wiki.validate_pages(mut_img, self.game)
        self.assertTrue(any("unexpected image link" in e for e in errs))

        # 4. Placeholder token
        mut_todo = dict(self.pages)
        mut_todo["Restoration-of-Grado-ZH-Ch01.md"] += "\nTODO: finish section\n"
        errs = generate_wiki.validate_pages(mut_todo, self.game)
        self.assertTrue(any("placeholder token TODO" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
