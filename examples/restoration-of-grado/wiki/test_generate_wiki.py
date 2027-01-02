"""Focused behavioral and structural tests for Restoration of Grado trilingual wiki generation (TC-GRADO-WIKI-001)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import re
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
import render_portraits  # noqa: E402
import story_script  # noqa: E402
import wiki_slugs  # noqa: E402


class TestGradoTrilingualWiki(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.game = data_loader.load_game_data(REPO_ROOT)
        cls.pages = generate_wiki.build_all_pages(cls.game)

    def test_exact_page_count_and_validation_clean(self) -> None:
        # Home* (3) + Projects* (3) + _Sidebar + 3 locales * (1 portal + 22 walkthroughs + 22 story pages + 12 data/guide pages) = 178
        self.assertEqual(len(self.pages), 178)
        errors = generate_wiki.validate_pages(self.pages, self.game)
        self.assertEqual(errors, [])

    def test_expected_stats_cap_coloring_boundaries(self) -> None:
        stats = {"hp": 60.0, "pow": 25.0, "skl": 24.96, "spd": 26.0,
                 "lck": 30.0, "def": 20.0, "res": 0.0}
        cls = {"max": {"hp": 60, "pow": 25, "skl": 25, "spd": 26,
                       "lck": 99, "def": 21, "res": 0}}
        self.assertEqual(
            generate_wiki.fmt_expected_stats(stats, cls).split(" | "),
            [r"$\color{green}{60.0}$", r"$\color{green}{25.0}$", "25.0",
             r"$\color{green}{26.0}$", r"$\color{green}{30.0}$", "20.0",
             r"$\color{green}{0.0}$"],
        )
        stats = dict.fromkeys(stats, 20.0)
        self.assertEqual(generate_wiki.fmt_expected_stats(stats, {}).count(r"\color{green}"), 6)
        self.assertNotIn(r"\color{green}", generate_wiki.fmt_expected_stats(stats, {}, 30))

    def test_expected_stats_coloring_all_routes_and_locales(self) -> None:
        from copy import deepcopy
        from dataclasses import replace
        from unittest.mock import patch

        stats = ("hp", "pow", "skl", "spd", "lck", "def", "res")
        game = deepcopy(self.game)
        game.playable = [
            replace(pc, base_stats=dict.fromkeys(stats, 100), growths=dict.fromkeys(stats, 100))
            for pc in game.playable
        ]
        for locale in ("en", "ja", "zh-Hans"):
            for branches in (game.promo_branches, {}):
                with self.subTest(locale=locale, promotions=bool(branches)):
                    fixture = replace(game, promo_branches=branches)
                    if not branches:
                        fixture = replace(fixture, playable=[
                            pc for pc in fixture.playable if pc.join_class != "CLASS_RECRUIT"
                        ])
                    colored = generate_wiki.render_characters_growths(fixture, locale)
                    with patch.object(
                        generate_wiki, "fmt_expected_stats",
                        side_effect=lambda values, cls, default_cap=20:
                            " | ".join(f"{values[s]:.1f}" for s in stats),
                    ):
                        plain = generate_wiki.render_characters_growths(fixture, locale)
                    colored_rows = [line for line in colored.splitlines() if "(Lv.20)" in line
                                    or "(20/20)" in line or "(10/20/20)" in line]
                    plain_rows = [line for line in plain.splitlines() if "(Lv.20)" in line
                                  or "(20/20)" in line or "(10/20/20)" in line]
                    self.assertGreaterEqual(len(colored_rows), len(fixture.playable))
                    self.assertEqual(len(colored_rows), len(plain_rows))
                    for row, control in zip(colored_rows, plain_rows):
                        cells = [cell.strip() for cell in row.split("|")[3:-1]]
                        self.assertEqual(len(cells), 7)
                        self.assertTrue(all(cell.startswith(r"$\color{green}{") for cell in cells))
                        self.assertEqual(re.sub(r"\$\\color\{green\}\{([^}]+)\}\$", r"\1", row), control)

    def test_expected_stats_live_final_class_caps(self) -> None:
        for locale in ("en", "ja", "zh-Hans"):
            page = generate_wiki.render_characters_growths(self.game, locale)
            capped = uncapped = 0
            for row in page.splitlines():
                if "(Lv.20)" not in row and "(20/20)" not in row and "(10/20/20)" not in row:
                    continue
                cells = [cell.strip() for cell in row.split("|")[1:-1]]
                pc = next(pc for pc in self.game.playable
                          if cells[0] == f"**{generate_wiki.esc_md(pc.names[locale])}**")
                if pc.join_class == "CLASS_RECRUIT":
                    targets = [fin for mid in self.game.promo_branches[pc.join_class]
                               for fin in self.game.promo_branches[mid]]
                elif "CA_PROMOTED" in self.game.classes_by_id[pc.join_class].get("attributes", []):
                    targets = [pc.join_class]
                else:
                    targets = self.game.promo_branches.get(pc.join_class) or [pc.join_class]
                class_name = cells[1].split(" → ")[-1].split(" (")[0]
                matches = [cid for cid in targets
                           if generate_wiki.esc_md(generate_wiki.fmt_class(self.game, cid, locale))
                           == class_name]
                self.assertTrue(matches, class_name)
                target = matches[0]
                caps = self.game.classes_by_id[target]["max"]
                if pc.join_class == "CLASS_RECRUIT":
                    mid = next(cid for cid in self.game.promo_branches[pc.join_class]
                               if generate_wiki.esc_md(generate_wiki.fmt_class(self.game, cid, locale))
                               == cells[1].split(" → ")[0])
                    expected = generate_wiki.compute_expected_stats(self.game, pc, mid, 9, 19)
                    gains = self.game.classes_by_id[target].get("promotionGain", {})
                    expected = {
                        stat: min(30 if stat == "lck" else caps[stat],
                                  min(30 if stat == "lck" else caps[stat],
                                      value + (0 if stat == "lck" else gains.get(stat, 0)))
                                  + 19 * (pc.growths[stat] / 100))
                        for stat, value in expected.items()
                    }
                else:
                    promoted = "(20/20)" in cells[1]
                    expected = generate_wiki.compute_expected_stats(
                        self.game, pc, target if promoted else None,
                        max(0, 20 - pc.join_level), 19 if promoted else 0,
                    )
                for stat, cell in zip(("hp", "pow", "skl", "spd", "lck", "def", "res"), cells[2:]):
                    cap = 30 if stat == "lck" else caps[stat]
                    match = re.fullmatch(r"\$\\color\{green\}\{([0-9]+\.[0-9])\}\$", cell)
                    self.assertEqual(bool(match), expected[stat] >= cap)
                    self.assertEqual(match[1] if match else cell, f"{expected[stat]:.1f}")
                    if match:
                        self.assertEqual(float(match[1]), cap)
                        capped += 1
                    else:
                        self.assertLess(expected[stat], cap)
                        uncapped += 1
            self.assertGreater(capped, 0)
            self.assertGreater(uncapped, 0)

    def test_trilingual_framework_home_and_sidebar_parity(self) -> None:
        for fn in (
            "Home.md",
            "Home-JA.md",
            "Home-ZH.md",
            "Projects-Built-on-FE8-Expansion.md",
            "Projects-Built-on-FE8-Expansion-JA.md",
            "Projects-Built-on-FE8-Expansion-ZH.md",
            "_Sidebar.md",
        ):
            self.assertIn(fn, self.pages)
        self.assertIn("[日本語](Home-JA)", self.pages["Home.md"])
        self.assertIn("[简体中文](Home-ZH)", self.pages["Home.md"])
        self.assertIn("Projects-Built-on-FE8-Expansion", self.pages["Home.md"])
        self.assertIn("Projects-Built-on-FE8-Expansion-JA", self.pages["Home-JA.md"])
        self.assertIn("Projects-Built-on-FE8-Expansion-ZH", self.pages["Home-ZH.md"])
        self.assertIn("Restoration of Grado", self.pages["Projects-Built-on-FE8-Expansion.md"])
        self.assertIn("Restoration-of-Grado-EN", self.pages["Projects-Built-on-FE8-Expansion.md"])
        self.assertIn("Restoration-of-Grado-JA", self.pages["Projects-Built-on-FE8-Expansion-JA.md"])
        self.assertIn("Restoration-of-Grado-ZH", self.pages["Projects-Built-on-FE8-Expansion-ZH.md"])
        self.assertIn("blob/master/docs/ja/quickstart.md", self.pages["Home-JA.md"])
        self.assertIn("blob/master/docs/zh-Hans/quickstart.md", self.pages["Home-ZH.md"])
        self.assertIn("](Home-JA)", self.pages["Restoration-of-Grado-JA.md"])
        self.assertIn("](Home-ZH)", self.pages["Restoration-of-Grado-ZH.md"])
        self.assertIn("](Home)", self.pages["Restoration-of-Grado-EN.md"])

    def test_custom_configured_home_slugs_propagate_to_portal_and_validation(self) -> None:
        import json
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp)
            shutil.copytree(REPO_ROOT / "docs/i18n", fake_root / "docs/i18n")
            manifest = json.loads((fake_root / "docs/i18n/manifest.json").read_text(encoding="utf-8"))
            portal_path = fake_root / "docs/i18n/wiki_portal.json"
            portal = json.loads(portal_path.read_text(encoding="utf-8"))
            needed_paths = {"Makefile"}
            for doc in manifest["documents"]:
                needed_paths.update(doc["locales"].values())
            for field in ("quickstart_links", "governance_links", "sidebar_docs"):
                for item in portal[field]:
                    needed_paths.add(item["doc"])
            for row in portal["contributor_paths"]:
                for lk in row["links"]:
                    needed_paths.add(lk["doc"])
            for proj in portal["projects_list"]:
                if proj.get("source_doc"):
                    needed_paths.add(proj["source_doc"])
            if portal.get("social_preview_image"):
                needed_paths.add(portal["social_preview_image"])
            for rel in needed_paths:
                dst = fake_root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO_ROOT / rel, dst)

            portal["home_pages"] = {"en": "Portal-EN", "ja": "Portal-JA", "zh-Hans": "Portal-ZH"}
            portal_path.write_text(json.dumps(portal, indent=2) + "\n", encoding="utf-8")

            custom_pages = generate_wiki.build_all_pages(self.game, repo_root=fake_root)
            self.assertEqual(len(custom_pages), 178)
            self.assertIn("Portal-EN.md", custom_pages)
            self.assertIn("Portal-JA.md", custom_pages)
            self.assertIn("Portal-ZH.md", custom_pages)
            self.assertIn("](Portal-JA)", custom_pages["Restoration-of-Grado-JA.md"])
            self.assertIn("](Portal-ZH)", custom_pages["Restoration-of-Grado-ZH.md"])
            self.assertIn("](Portal-EN)", custom_pages["Restoration-of-Grado-EN.md"])
            self.assertEqual(generate_wiki.validate_pages(custom_pages, self.game, repo_root=fake_root), [])

            # Negative control: broken repo file in wiki_portal.json fails generate_wiki.validate_pages before publishing.
            portal["quickstart_links"].append(
                {"doc": "docs/does-not-exist.md", "label": {"en": "Bad", "ja": "不正", "zh-Hans": "无效"}}
            )
            portal_path.write_text(json.dumps(portal, indent=2) + "\n", encoding="utf-8")
            broken_pages = generate_wiki.build_all_pages(self.game, repo_root=fake_root)
            broken_errs = generate_wiki.validate_pages(broken_pages, self.game, repo_root=fake_root)
            self.assertTrue(
                any("links to missing repo file 'docs/does-not-exist.md'" in e for e in broken_errs),
                broken_errs,
            )

    def test_validate_pages_rejects_mutated_supplied_showcase_page(self) -> None:
        mutated = dict(self.pages)
        # Drop the localized Restoration of Grado listing row while keeping switcher links intact.
        ja_fn = "Projects-Built-on-FE8-Expansion-JA.md"
        mutated[ja_fn] = "\n".join(
            ln for ln in mutated[ja_fn].splitlines() if "Restoration-of-Grado-JA" not in ln
        ) + "\n"
        errs = generate_wiki.validate_pages(mutated, self.game)
        self.assertTrue(
            any(f"{ja_fn}: supplied framework page diverges" in e for e in errs),
            errs,
        )

    def test_deterministic_regeneration(self) -> None:
        second = generate_wiki.build_all_pages(self.game)
        self.assertEqual(self.pages, second)

    def test_all_chapter_terrains_mapped_in_terrain_char(self) -> None:
        used_terrains = {
            terr
            for ch in self.game.chapters
            for row in ch.terrain_grid
            for terr in row
        }
        unmapped = sorted(t for t in used_terrains if t not in generate_wiki.TERRAIN_CHAR)
        self.assertEqual(
            unmapped,
            [],
            f"Unmapped terrain constants in Tactical Terrain Map TERRAIN_CHAR: {unmapped}",
        )
        for wall_terr in ("TERRAIN_BRACE", "TERRAIN_TILE_2C", "TERRAIN_TILE_2E", "TERRAIN_BONE", "TERRAIN_DARK"):
            self.assertEqual(generate_wiki.TERRAIN_CHAR[wall_terr], "#")

    def test_cli_write_and_validate_in_temp_dir(self) -> None:
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            rc = generate_wiki.main(["--repo-root", str(REPO_ROOT), "--out-dir", str(out_dir), "--validate"])
            self.assertEqual(rc, 0)
            written = sorted(p.name for p in out_dir.glob("*.md"))
            self.assertEqual(len(written), 178)
            self.assertIn("Home.md", written)
            self.assertIn("Home-JA.md", written)
            self.assertIn("Home-ZH.md", written)
            self.assertIn("Projects-Built-on-FE8-Expansion.md", written)
            self.assertIn("Projects-Built-on-FE8-Expansion-JA.md", written)
            self.assertIn("Projects-Built-on-FE8-Expansion-ZH.md", written)
            self.assertIn("_Sidebar.md", written)
            for slug in ("ZH", "EN", "JA"):
                self.assertIn(f"Restoration-of-Grado-{slug}.md", written)
                self.assertIn(f"Restoration-of-Grado-{slug}-Differences.md", written)
                self.assertIn(f"Restoration-of-Grado-{slug}-Ch00.md", written)
                self.assertIn(f"Restoration-of-Grado-{slug}-Ch00-Story.md", written)
                self.assertIn(f"Restoration-of-Grado-{slug}-ChFinal.md", written)
                self.assertIn(f"Restoration-of-Grado-{slug}-ChFinal-Story.md", written)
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
            # Verify all 26 rendered playable character portrait PNGs exist and are 80x72 RGBA
            portrait_pngs = sorted((out_dir / "images/portraits").glob("*.png"))
            self.assertEqual(len(portrait_pngs), 26)
            for pc in self.game.playable:
                ppath = out_dir / "images/portraits" / f"{pc.slug.lower()}.png"
                self.assertTrue(ppath.is_file(), f"Missing rendered portrait {ppath}")
                with Image.open(ppath) as pim:
                    self.assertEqual(pim.size, (render_portraits.PORTRAIT_W, render_portraits.PORTRAIT_H))
                    self.assertEqual(pim.mode, "RGBA")
            # Verify all 8 rendered original character animated full-face GIFs exist and are 96x80 animated
            full_gifs = sorted((out_dir / "images/portraits").glob("*_full.gif"))
            originals = [pc for pc in self.game.playable if pc.role == "original"]
            self.assertEqual(len(originals), 8)
            self.assertEqual(len(full_gifs), 8)
            for pc in originals:
                gpath = out_dir / "images/portraits" / f"{pc.slug.lower()}_full.gif"
                self.assertTrue(gpath.is_file(), f"Missing animated full portrait GIF {gpath}")
                with Image.open(gpath) as gim:
                    self.assertEqual(gim.size, (render_portraits.FULL_PORTRAIT_W, render_portraits.FULL_PORTRAIT_H))
                    self.assertTrue(getattr(gim, "is_animated", False))
                    self.assertEqual(gim.n_frames, len(render_portraits.FULL_PORTRAIT_ANIMATION_SCRIPT))

    def test_game_data_parity_across_all_three_locales(self) -> None:
        # Verify key playable stats, bosses, shops, gaiden unlocks, and 4 national endings across zh-Hans/en/ja
        self.assertEqual(len(self.game.playable), 26)
        self.assertEqual(len(self.game.chapters), 22)
        self.assertEqual(sum(len(c.shops) for c in self.game.chapters), 8)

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
            self.assertIn("(13, 2)", ch17_md)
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

            # Ch.02 initial Enemy Roster includes Turn-1 Roderich + 2 guards (8 Easy, 9 Normal) + Civic Hall area event (9,5)-(15,8) + Wave 2 is LOCAL-only
            ch02_md = self.pages[f"Restoration-of-Grado-{slug}-Ch02.md"]
            self.assertIn("**`E9`**", ch02_md)     # 3 Roderich group + 2 wavering + 4 normal = 9 initial Turn-1 enemies
            self.assertNotIn("**`E10`**", ch02_md)
            self.assertIn("**8**", ch02_md)        # 3 Roderich group + 2 wavering + 3 easy = 8 easy enemies
            self.assertIn("(9, 5)–(15, 8)", ch02_md)
            self.assertIn("**`R1`**", ch02_md)
            wave2_headings = [ln for ln in ch02_md.splitlines() if ln.startswith("#### ") and ("Wave 2" in ln or "第 2 波" in ln or "増援第2波" in ln)]
            self.assertEqual(len(wave2_headings), 2)
            for ln in wave2_headings:
                self.assertNotIn("`COUNCIL`/`LOCAL`", ln)
                self.assertIn("`LOCAL`", ln)

            # Ch.01 & Ch.03 Prep-screen P# tables use generic deployment slots (no dummy sentinel names)
            ch00_p_sec = ch00_md.split("###")[1] if "###" in ch00_md else ch00_md
            self.assertIn(self.game.playable_by_slug["DUESSEL"].names[loc], ch00_md)

            # Ch.08 documents all 5 Desert Hidden Treasures (Areas A..E) and Ch.09 documents playable Arena (19, 14)
            ch08_md = self.pages[f"Restoration-of-Grado-{slug}-Ch08.md"]
            for area_lbl in ("**`A`**", "**`B`**", "**`C`**", "**`D`**", "**`E`**"):
                self.assertIn(area_lbl, ch08_md)
            self.assertIn("(2, 0)–(4, 4)", ch08_md)
            self.assertIn("(18, 13)–(20, 15)", ch08_md)

            ch09_md = self.pages[f"Restoration-of-Grado-{slug}-Ch09.md"]
            self.assertIn("(19, 14)", ch09_md)
            ch09_rows = {
                int(ln.split("|")[0].strip()): ln.split("|")[1]
                for ln in ch09_md.splitlines()
                if "|" in ln and ln.split("|")[0].strip().isdigit()
            }
            self.assertEqual(ch09_rows[14][19], "@")
            self.assertEqual(ch09_rows[13][18:21], "###")

            # Indoor stairwell/stele Visit/House overlays render at exact map cells too
            for ch_tag, vx, vy, exp_ch in (("Ch05", 3, 2, "V"), ("Ch05x", 7, 8, "H"), ("Ch17", 13, 2, "V"), ("Ch18", 22, 14, "V")):
                in_md = self.pages[f"Restoration-of-Grado-{slug}-{ch_tag}.md"]
                in_rows = {
                    int(ln.split("|")[0].strip()): ln.split("|")[1]
                    for ln in in_md.splitlines()
                    if "|" in ln and ln.split("|")[0].strip().isdigit()
                }
                self.assertEqual(in_rows[vy][vx], exp_ch)
            ch01_md = self.pages[f"Restoration-of-Grado-{slug}-Ch01.md"]
            ch01_p_lines = [ln for ln in ch01_md.splitlines() if ln.startswith("| **`P")]
            self.assertTrue(ch01_p_lines)
            for pln in ch01_p_lines:
                self.assertNotIn(self.game.playable_by_slug["ODO"].names[loc], pln)
                self.assertNotIn(self.game.playable_by_slug["PERRIN"].names[loc], pln)
                self.assertNotIn(self.game.playable_by_slug["REVA"].names[loc], pln)
            ch03_md = self.pages[f"Restoration-of-Grado-{slug}-Ch03.md"]
            ch03_p1 = [ln for ln in ch03_md.splitlines() if ln.startswith("| **`P1`**")]
            self.assertEqual(len(ch03_p1), 1)
            self.assertNotIn(self.game.playable_by_slug["CORMAG"].names[loc], ch03_p1[0])

            # Ch.03 includes dynamic Turn 3/5/7 Reinforcement tables, Area A banner, and 7 Easy enemies
            self.assertIn("**`A`**", ch03_md)
            self.assertIn("**7**", ch03_md)     # 3 wavering + 4 easy = 7 easy enemies
            self.assertIn("**`R1`**", ch03_md)

            # Ch.12 documents Boss-alive & Turn-6 STATE-TRUTH = FULL suppression
            ch12_md = self.pages[f"Restoration-of-Grado-{slug}-Ch12.md"]
            self.assertIn("TRUTH = FULL", ch12_md)

            # Ch.11 resolves GRADO_CH11_DELIVERY_X1..Y2 -> Area A (23, 7)–(25, 9)
            ch11_md = self.pages[f"Restoration-of-Grado-{slug}-Ch11.md"]
            self.assertIn("(23, 7)–(25, 9)", ch11_md)

            # Bosses page must NOT list cutscene-only Ch.02 as a Roderich combat appearance
            bosses_md = self.pages[f"Restoration-of-Grado-{slug}-Bosses.md"]
            rod_name = generate_wiki.fmt_char_name(self.game, "GRADO_CHAR_RODERICH", loc)
            rod_lines = [ln for ln in bosses_md.splitlines() if f"| **{rod_name}** |" in ln]
            self.assertTrue(rod_lines)
            for rln in rod_lines:
                self.assertNotIn(f"Restoration-of-Grado-{slug}-Ch02", rln)

            # Ch.18x marks all 5 memory areas A..E
            ch18x_md = self.pages[f"Restoration-of-Grado-{slug}-Ch18x.md"]
            for ltr in ("A", "B", "C", "D", "E"):
                self.assertIn(f"**`{ltr}`**", ch18x_md)

            # Differences page + Portal highlight cover Amelia/Duessel rebalance, exact vanilla recruitment levels, 8 original characters, & Epoch 256
            diff_md = self.pages[f"Restoration-of-Grado-{slug}-Differences.md"]
            self.assertIn("CA_LORD", diff_md)
            self.assertIn("395%", diff_md)
            self.assertIn("Epoch 256", diff_md)
            self.assertIn("CHARACTER_GILLIAM", diff_md)
            # Verify vanilla recruitment levels come from src/events_udefs.c (not characters.json baseLevel)
            ewan_name = self.game.playable_by_slug["EWAN"].names[loc]
            ewan_rows = [ln for ln in diff_md.splitlines() if f"**[{ewan_name}]" in ln]
            self.assertEqual(len(ewan_rows), 1)
            self.assertIn("Lv.1", ewan_rows[0])
            self.assertNotIn("Lv.2", ewan_rows[0])
            knoll_name = self.game.playable_by_slug["KNOLL"].names[loc]
            knoll_rows = [ln for ln in diff_md.splitlines() if f"**[{knoll_name}]" in ln]
            self.assertEqual(len(knoll_rows), 1)
            self.assertIn("Lv.10", knoll_rows[0])
            saleh_name = self.game.playable_by_slug["SALEH"].names[loc]
            saleh_rows = [ln for ln in diff_md.splitlines() if f"**[{saleh_name}]" in ln]
            self.assertEqual(len(saleh_rows), 1)
            self.assertIn("Lv.1", saleh_rows[0])
            self.assertIn("Lv.4", saleh_rows[0])
            duessel_name = self.game.playable_by_slug["DUESSEL"].names[loc]
            duessel_rows = [ln for ln in diff_md.splitlines() if f"**[{duessel_name}]" in ln]
            self.assertEqual(len(duessel_rows), 1)
            self.assertIn("Lv.8", duessel_rows[0])
            self.assertIn("Lv.10", duessel_rows[0])
            cormag_name = self.game.playable_by_slug["CORMAG"].names[loc]
            cormag_rows = [ln for ln in diff_md.splitlines() if f"**[{cormag_name}]" in ln]
            self.assertEqual(len(cormag_rows), 1)
            self.assertIn("Lv.9", cormag_rows[0])
            self.assertIn("Lv.11", cormag_rows[0])
            portal_md = self.pages[f"Restoration-of-Grado-{slug}.md"]
            self.assertIn(f"Restoration-of-Grado-{slug}-Differences", portal_md)

    def test_negative_control_missing_arena_glyph_fails_rendered_map_cell(self) -> None:
        ch09 = next(ch for ch in self.game.chapters if ch.key == "CH09")
        orig = generate_wiki.TERRAIN_CHAR.get("TERRAIN_ARENA_REGULAR")
        try:
            generate_wiki.TERRAIN_CHAR["TERRAIN_ARENA_REGULAR"] = "."
            mutated_md = generate_wiki.render_tactical_map(self.game, ch09, "en")
            rows = {
                int(ln.split("|")[0].strip()): ln.split("|")[1]
                for ln in mutated_md.splitlines()
                if "|" in ln and ln.split("|")[0].strip().isdigit()
            }
            self.assertNotEqual(rows[14][19], "@")
            self.assertEqual(rows[14][19], ".")
        finally:
            if orig is not None:
                generate_wiki.TERRAIN_CHAR["TERRAIN_ARENA_REGULAR"] = orig

    def test_pixel_level_map_decoding_overlays_and_negative_controls(self) -> None:
        from dataclasses import replace
        import numpy as np
        from PIL import Image

        # 1. Synthetic GBA 4bpp decode + palette bank + H/V flip + animated tile 0x100 fixture
        # Tile 1 has palette index 1 at top-left (0, 0) and index 2 at bottom-right (7, 7);
        # Animated tile 0x100 has palette index 3 at top-left (0, 0).
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            obj_gray = np.full((16, 256), 255, dtype=np.uint8)  # 255 -> index 0
            # Tile 1 sits at x=8..15, y=0..7
            obj_gray[0, 8] = 255 - 1 * 17   # idx 1 at (0, 0)
            obj_gray[7, 15] = 255 - 2 * 17  # idx 2 at (7, 7)
            obj_png = tdir / "obj.png"
            Image.fromarray(obj_gray, mode="L").save(obj_png)

            anim_gray = np.full((8, 256), 255, dtype=np.uint8)
            anim_gray[0, 0] = 255 - 3 * 17  # idx 3 at (0, 0) of tile 0x100
            anim_png = tdir / "anim.png"
            Image.fromarray(anim_gray, mode="L").save(anim_png)

            tiles = render_maps._load_object_tiles(obj_png, anim_png)
            self.assertEqual(int(tiles[1, 0, 0]), 1)
            self.assertEqual(int(tiles[1, 7, 7]), 2)
            self.assertEqual(int(tiles[0x100, 0, 0]), 3)

            palettes = np.zeros((16, 16, 3), dtype=np.uint8)
            palettes[0, 1] = (10, 20, 30)
            palettes[0, 2] = (40, 50, 60)
            palettes[1, 1] = (110, 120, 130)
            palettes[1, 2] = (140, 150, 160)
            palettes[2, 3] = (200, 210, 220)

            # Metatile 0:
            #   TL = tile 1, pal 0 (unflipped) -> (0,0)=pal0[1], (7,7)=pal0[2]
            #   TR = tile 1, pal 1, H-flip (0x400) -> (0,7) of subtile = (0,15) has pal1[1]
            #   BL = tile 1, pal 0, V-flip (0x800) -> (7,0) of subtile = (15,0) has pal0[1]
            #   BR = anim tile 0x100, pal 2 -> (8,8) has pal2[3]
            tileconfig = [(
                1 | (0 << 12),
                1 | 0x400 | (1 << 12),
                1 | 0x800 | (0 << 12),
                0x100 | (2 << 12),
            )]
            base = render_maps._render_raw_gba_map(tiles, palettes, tileconfig, [[0]])
            arr = np.asarray(base)
            self.assertEqual(tuple(arr[0, 0]), (10, 20, 30))
            self.assertEqual(tuple(arr[7, 7]), (40, 50, 60))
            self.assertEqual(tuple(arr[0, 15]), (110, 120, 130))
            self.assertEqual(tuple(arr[7, 8]), (140, 150, 160))
            self.assertEqual(tuple(arr[15, 0]), (10, 20, 30))
            self.assertEqual(tuple(arr[8, 8]), (200, 210, 220))

        # 2. Real chapter rendering: tileset richness, exact overlay coordinates, and negative controls
        renderer = render_maps.ChapterMapRenderer(self.game)
        ch00 = self.game.chapters_by_key["CH00"]
        ch02 = self.game.chapters_by_key["CH02"]
        ch11 = self.game.chapters_by_key["CH11"]

        def tile_patch(arr: np.ndarray, tx: int, ty: int) -> np.ndarray:
            x0 = render_maps.MARGIN_LEFT + tx * render_maps.TILE_PX
            y0 = render_maps.MARGIN_TOP + ty * render_maps.TILE_PX
            return arr[y0 : y0 + render_maps.TILE_PX, x0 : x0 + render_maps.TILE_PX]

        def has_color(patch: np.ndarray, rgb: tuple[int, int, int]) -> bool:
            return bool(np.any(np.all(patch == np.array(rgb, dtype=np.uint8), axis=-1)))

        arr00 = np.asarray(renderer.render_chapter_image(ch00))
        map00 = arr00[
            render_maps.MARGIN_TOP : render_maps.MARGIN_TOP + ch00.height * render_maps.TILE_PX,
            render_maps.MARGIN_LEFT : render_maps.MARGIN_LEFT + ch00.width * render_maps.TILE_PX,
        ]
        # Reject blank/solid canvas: live FE8 tileset must render many distinct RGB colors
        self.assertGreater(len(np.unique(map00.reshape(-1, 3), axis=0)), 32)
        # Ch.00 P1 (Amelia) must render Player blue outline (29, 78, 216) at her exact starting tile
        idx00 = render_maps.assign_chapter_map_indices(self.game, ch00)
        p1_u = idx00.player_badges[0][1]
        self.assertTrue(has_color(tile_patch(arr00, p1_u.x, p1_u.y), (29, 78, 216)))

        # Ch.11 Area A (23, 7)-(25, 9) must render crimson rectangle border (220, 20, 60) on top-left & bottom-right tiles
        arr11 = np.asarray(renderer.render_chapter_image(ch11))
        self.assertTrue(has_color(tile_patch(arr11, 23, 7), (220, 20, 60)))
        self.assertTrue(has_color(tile_patch(arr11, 25, 9), (220, 20, 60)))

        # Ch.02 Turn-1 enemies include Roderich + 2 guards (9 total: E1 Roderich at (13,2) & E9 Drus at (14,1) render Boss gold rings),
        # Civic Hall area (9,5)-(15,8) renders crimson border, and R1 renders amber (217, 119, 6).
        arr02 = np.asarray(renderer.render_chapter_image(ch02))
        idx02 = render_maps.assign_chapter_map_indices(self.game, ch02)
        self.assertEqual(len(idx02.enemy_badges), 9)
        boss_matches = [u for _, u, is_boss in idx02.enemy_badges if is_boss]
        self.assertEqual(len(boss_matches), 2)
        for bu in boss_matches:
            self.assertTrue(has_color(tile_patch(arr02, bu.x, bu.y), (250, 204, 21)))
        self.assertTrue(has_color(tile_patch(arr02, 9, 5), (220, 20, 60)))
        _, rx, ry = idx02.reinf_badges[0]
        self.assertTrue(has_color(tile_patch(arr02, rx, ry), (217, 119, 6)))

        # Negative controls:
        # (a) Stripping all units/areas removes crimson border & blue badge pixels
        ch11_bare = replace(ch11, area_events=[], player_start_units=[], npc_units=[], initial_enemies_normal=[], reinforcement_waves=[])
        arr11_bare = np.asarray(renderer.render_chapter_image(ch11_bare))
        self.assertFalse(has_color(tile_patch(arr11_bare, 23, 7), (220, 20, 60)))
        # (b) Swapping palette/tileset changes underlying GBA map pixels measurably
        ch00_alt_pal = replace(ch00, palette_id=ch11.palette_id)
        arr00_alt = np.asarray(renderer.render_chapter_image(ch00_alt_pal))
        self.assertFalse(np.array_equal(arr00, arr00_alt))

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

            # Ch.17: 3,000G belongs to Master Seal chest (22, 15), not Garm chest (3, 2); Gleipnir has no monster eff
            ch17_md = self.pages[f"Restoration-of-Grado-{slug}-Ch17.md"]
            self.assertIn("(22, 15)", ch17_md)
            for line in ch17_md.splitlines():
                if "`(3, 2)`" in line:
                    self.assertNotIn("3,000G", line)
                if "`(22, 15)`" in line:
                    self.assertIn("3,000G", line)
                if "Gleipnir" in line or "格雷普尼尔" in line or "グレイプニル" in line:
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

            # Ch.13/Ch.15/Ch.16/Choices-Endings/Differences reflect #707 expanded coordinates across all 3 locales
            ch13_md = self.pages[f"Restoration-of-Grado-{slug}-Ch13.md"]
            ch15_md = self.pages[f"Restoration-of-Grado-{slug}-Ch15.md"]
            ch16_md = self.pages[f"Restoration-of-Grado-{slug}-Ch16.md"]
            diff_md = self.pages[f"Restoration-of-Grado-{slug}-Differences.md"]
            self.assertIn("(18, 3)", ch13_md)
            self.assertNotIn("`(12, 3)`", ch13_md)
            self.assertIn("(21, 7)", ch15_md)
            self.assertNotIn("`(15, 5)`", ch15_md)
            self.assertIn("(22, 10)", ch16_md)
            self.assertIn("(22, 3)", ch16_md)
            self.assertIn("(23, 3)", ch16_md)
            self.assertNotIn("`(16, 8)`", ch16_md)
            self.assertNotIn("`(16, 3)`", ch16_md)
            self.assertNotIn("`(17, 3)`", ch16_md)
            self.assertIn("(19,3)", diff_md)
            self.assertIn("(22,3)", diff_md)
            self.assertIn("(23,3)", diff_md)
            self.assertNotIn("(13,3)", diff_md)
            self.assertNotIn("(16,3)", diff_md)
            self.assertNotIn("(17,3)", diff_md)
            self.assertNotIn("(10,2)", diff_md)

            # Choices-Endings CH-FINAL consequence coordinates match live chfinal_events.c spawns
            choices_md = self.pages[f"Restoration-of-Grado-{slug}-Choices-Endings.md"]
            for exp_coord in ("(22, 10)", "(14, 4)", "(13, 2)", "(12, 14)", "(22, 14)"):
                self.assertIn(f"`{exp_coord}`", choices_md)
            for stale_coord in ("(5, 5)", "(14, 9)", "(16, 8)", "(10, 4)", "(10, 2)", "(9, 10)", "(16, 10)"):
                self.assertNotIn(f"`{stale_coord}`", choices_md)
            live_coords = generate_wiki._chfinal_consequence_coords(self.game)
            for flag_token, key_name in (
                ("TRUTH = SEALED", "witness_coord"),
                ("RATION = CAPITAL", "abandon_coord"),
                ("RAUSTEN-DATA = RETAIN", "data_coord"),
                ("RODERICH = KILLED", "martyr_coord"),
                ("RAUSTEN-MED = REFUSE", "med_npc_coord"),
            ):
                row = next(
                    (ln for ln in choices_md.splitlines() if ln.strip().startswith("|") and f"`{flag_token}`" in ln),
                    "",
                )
                self.assertIn(f"`{live_coords[key_name]}`", row)

            # Spot-check #648 repositioned chapter enemy coordinates emit directly from ch*_events.c
            self.assertIn("(11, 2)", self.pages[f"Restoration-of-Grado-{slug}-Ch01.md"])
            self.assertIn("(15, 1)", self.pages[f"Restoration-of-Grado-{slug}-Ch01.md"])
            self.assertIn("(13, 3)", self.pages[f"Restoration-of-Grado-{slug}-Ch02.md"])
            self.assertIn("(9, 7)", self.pages[f"Restoration-of-Grado-{slug}-Ch02.md"])
            self.assertIn("(4, 4)", self.pages[f"Restoration-of-Grado-{slug}-ChFinal.md"])
            self.assertIn("(4, 2)", self.pages[f"Restoration-of-Grado-{slug}-ChFinal.md"])
            self.assertIn("(21, 5)", self.pages[f"Restoration-of-Grado-{slug}-ChFinal.md"])

    def test_chfinal_consequence_coords_sync_dynamically_when_source_units_move(self) -> None:
        import copy

        moved_game = copy.deepcopy(self.game)
        ch_final = moved_game.chapters_by_key["CHFINAL"]
        moved_wave_coords = {
            "sGradoChFinalWitnessWave": (1, 9),
            "sGradoChFinalAbandonWave": (2, 8),
            "sGradoChFinalDataNode": (3, 7),
            "sGradoChFinalMartyrWave": (4, 6),
        }
        for wave in ch_final.reinforcement_waves:
            if wave.array_name in moved_wave_coords:
                nx, ny = moved_wave_coords[wave.array_name]
                wave.units[0].x = nx
                wave.units[0].y = ny
        for npc in ch_final.npc_units:
            if npc.char_index == "GRADO_CHAR_CHFINAL_MED_NPC":
                npc.x, npc.y = 5, 4

        expected_rows = (
            ("TRUTH = SEALED", "(1, 9)"),
            ("RATION = CAPITAL", "(2, 8)"),
            ("RAUSTEN-DATA = RETAIN", "(3, 7)"),
            ("RODERICH = KILLED", "(4, 6)"),
            ("RAUSTEN-MED = REFUSE", "(5, 4)"),
        )
        for loc in generate_wiki.LOCALES:
            rendered = generate_wiki.render_choices_endings(moved_game, loc)
            for flag_token, coord in expected_rows:
                row = next(
                    (ln for ln in rendered.splitlines() if ln.strip().startswith("|") and f"`{flag_token}`" in ln),
                    "",
                )
                self.assertIn(f"`{coord}`", row, f"{loc} `{flag_token}` row did not sync to `{coord}`")
            self.assertNotIn("`(4, 2)`", rendered)
            self.assertNotIn("`(21, 5)`", rendered)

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

        # 3b. Stale or swapped CH-FINAL consequence coordinates in Choices-Endings must fail loudly
        mut_stale = dict(self.pages)
        mut_stale["Restoration-of-Grado-EN-Choices-Endings.md"] = mut_stale[
            "Restoration-of-Grado-EN-Choices-Endings.md"
        ].replace("`(4, 2)`", "`(5, 5)`")
        errs = generate_wiki.validate_pages(mut_stale, self.game)
        self.assertTrue(any("TRUTH = SEALED" in e and "`(4, 2)`" in e for e in errs), errs)

        mut_swapped = dict(self.pages)
        swapped_body = mut_swapped["Restoration-of-Grado-EN-Choices-Endings.md"]
        swapped_body = swapped_body.replace("`(4, 2)`", "`__TMP_COORD__`").replace("`(21, 5)`", "`(4, 2)`").replace("`__TMP_COORD__`", "`(21, 5)`")
        mut_swapped["Restoration-of-Grado-EN-Choices-Endings.md"] = swapped_body
        errs = generate_wiki.validate_pages(mut_swapped, self.game)
        self.assertTrue(any("TRUTH = SEALED" in e and "`(4, 2)`" in e for e in errs), errs)
        self.assertTrue(any("RODERICH = KILLED" in e and "`(21, 5)`" in e for e in errs), errs)

        # 5. Unexpected / missing map or portrait image link fails validation
        mut_img = dict(self.pages)
        mut_img["Restoration-of-Grado-EN-Ch00.md"] += "\n![Bad](images/maps/NO_SUCH_MAP.png)\n"
        errs = generate_wiki.validate_pages(mut_img, self.game)
        self.assertTrue(any("unexpected image link" in e for e in errs))

        mut_bad_portrait = dict(self.pages)
        mut_bad_portrait["Restoration-of-Grado-EN-Characters-Recruitment.md"] += "\n![Bad](images/portraits/no_such_unit.png)\n"
        errs = generate_wiki.validate_pages(mut_bad_portrait, self.game)
        self.assertTrue(any("unexpected image link" in e for e in errs))

        mut_drop_portrait = dict(self.pages)
        mut_drop_portrait["Restoration-of-Grado-JA-Characters-Recruitment.md"] = (
            mut_drop_portrait["Restoration-of-Grado-JA-Characters-Recruitment.md"].replace("images/portraits/amelia.png", "")
        )
        errs = generate_wiki.validate_pages(mut_drop_portrait, self.game)
        self.assertTrue(any("missing portrait image images/portraits/amelia.png" in e for e in errs))

        # 4. Placeholder token
        mut_todo = dict(self.pages)
        mut_todo["Restoration-of-Grado-ZH-Ch01.md"] += "\nTODO: finish section\n"
        errs = generate_wiki.validate_pages(mut_todo, self.game)
        self.assertTrue(any("placeholder token TODO" in e for e in errs))

    def test_character_portraits_parity_pixel_decoding_and_negative_controls(self) -> None:
        import struct
        import numpy as np

        # 1. Every Character Recruitment & Profiles page across ZH/EN/JA pairs every playable character with its portrait
        for loc, slug in (("zh-Hans", "ZH"), ("en", "EN"), ("ja", "JA")):
            rec_md = self.pages[f"Restoration-of-Grado-{slug}-Characters-Recruitment.md"]
            for pc in self.game.playable:
                img_rel = f"images/portraits/{pc.slug.lower()}.png"
                row_matches = [
                    ln for ln in rec_md.splitlines()
                    if f"| **{generate_wiki.esc_md(pc.names[loc])}** |" in ln
                ]
                self.assertEqual(len(row_matches), 1, f"Expected 1 recruitment row for {pc.slug} in {slug}")
                self.assertIn(f"]({img_rel})", row_matches[0])

        # 2. ShouldFaceBeRaised() parsed from src/face.c + include/constants/faces.h
        raised_fids = render_portraits._parse_raised_portrait_ids(REPO_ROOT)
        self.assertEqual(raised_fids, {0x10, 0x19, 0x21, 0x23, 0x26})
        self.assertIn(self.game.playable_by_slug["AMELIA"].portrait_id, raised_fids)
        self.assertIn(self.game.playable_by_slug["EWAN"].portrait_id, raised_fids)
        self.assertIn(self.game.playable_by_slug["DOZLA"].portrait_id, raised_fids)
        self.assertNotIn(self.game.playable_by_slug["DUESSEL"].portrait_id, raised_fids)

        # 3. Synthetic RGB555 .agbpal + JASC .pal + PutFace80x72 mouth overlay & upper border clearing
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            # RGB555: idx 0 = (31,0,0), idx 1 = (0,31,0), idx 2 = (0,0,31), idx 3 = (31,31,0)
            agb_path = tdir / "test.agbpal"
            entries = [31, 31 << 5, 31 << 10, 31 | (31 << 5)] + [0] * 12
            agb_path.write_bytes(struct.pack("<16H", *entries))
            pal = render_portraits._load_agbpal_rgba(agb_path)
            self.assertEqual(tuple(pal[0]), (255, 0, 0, 0))    # index 0 must be transparent
            self.assertEqual(tuple(pal[1]), (0, 255, 0, 255))
            self.assertEqual(tuple(pal[2]), (0, 0, 255, 255))
            self.assertEqual(tuple(pal[3]), (255, 255, 0, 255))

            jasc_path = tdir / "test.pal"
            # Verify GBA RGB555 round-trip + full-range upconversion: (248>>3)*255//31 == 255
            jasc_lines = ["JASC-PAL", "0100", "16", "10 20 30", "248 40 64"] + ["0 0 0"] * 14
            jasc_path.write_text("\n".join(jasc_lines) + "\n", encoding="utf-8")
            jpal = render_portraits._load_jasc_pal_rgba(jasc_path)
            self.assertEqual(tuple(jpal[0]), (8, 16, 24, 0))
            self.assertEqual(tuple(jpal[1]), (255, 41, 65, 255))

        # Synthetic 32x256 portrait tileset:
        #   tile 0x00 filled with idx 1 (green); tile 0x07 filled with idx 2 (blue) to verify upper border clear;
        #   closed mouth tile 0x1C filled with idx 3 (yellow).
        sheet = np.zeros((32, 256), dtype=np.uint8)
        sheet[0:8, 0:8] = 1                    # tile 0x00
        sheet[0:8, 7 * 8 : 8 * 8] = 2          # tile 0x07 (used in border cols 0 and 9 of TSA)
        sheet[0:8, 0x1C * 8 : 0x1D * 8] = 3    # tile 0x1C (top-left of closed mouth)
        tsa_std = render_portraits._load_tsa_tilemap(REPO_ROOT / "graphics/misc/gBattleForecast_0.tsa.bin")
        tsa_rai = render_portraits._load_tsa_tilemap(REPO_ROOT / "graphics/misc/gBattleForecast_1.tsa.bin")
        syn_img = render_portraits._assemble_tileset_portrait_80x72(sheet, pal, tsa_std, x_mouth=3, y_mouth=5, raised=False)
        syn_arr = np.asarray(syn_img)
        self.assertEqual(syn_arr.shape, (72, 80, 4))
        # Upper outer border (row 0, col 0 & col 9) must be cleared to transparent (alpha=0)
        self.assertEqual(int(syn_arr[0, 0, 3]), 0)
        self.assertEqual(int(syn_arr[0, 79, 3]), 0)
        # Tile 0x00 sits at row 0, col 1 (x=8, y=0) -> green
        self.assertEqual(tuple(syn_arr[0, 8]), (0, 255, 0, 255))
        # Closed mouth 0x1C placed at (xMouth-1=2, yMouth=5) -> (x=16, y=40) -> yellow
        self.assertEqual(tuple(syn_arr[40, 16]), (255, 255, 0, 255))

        # Formatted 128x112 v2 (96x80) & v1 (80x72) sheets packed through _pack_formatted_sheet_to_tileset -> PutFace80x72:
        # verifies upper-margin clearing at (0, 0), raised vertical shift on center column (x=8), and mouthClosed stamping!
        v2_frames = {
            "main": [0, 0, 96, 80],
            "eyeOpen": [96, 48, 32, 16],
            "eyeClosed": [96, 64, 32, 16],
            "mouthClosed": [0, 80, 32, 16],
        }
        fmt_v2 = np.zeros((112, 128), dtype=np.uint8)
        fmt_v2[0, 8] = 1    # dropped upper-left outer margin -> must render transparent at (0, 0)
        fmt_v2[0, 16] = 1   # center col 0, row 0 -> renders green at (0, 8) when standard
        fmt_v2[8, 16] = 2   # center col 0, row 1 -> renders blue at (0, 8) when raised
        fmt_v2[80, 0] = 3   # mouthClosed top-left -> stamped at (xMouth-1=2, yMouth=4) => (32, 16)
        ts_v2 = render_portraits._pack_formatted_sheet_to_tileset(fmt_v2, v2_frames)
        v2_std = np.asarray(render_portraits._assemble_tileset_portrait_80x72(ts_v2, pal, tsa_std, 3, 4, raised=False))
        v2_rai = np.asarray(render_portraits._assemble_tileset_portrait_80x72(ts_v2, pal, tsa_rai, 3, 4, raised=True))
        self.assertEqual(int(v2_std[0, 0, 3]), 0)
        self.assertEqual(int(v2_rai[0, 0, 3]), 0)
        self.assertEqual(tuple(v2_std[0, 8]), (0, 255, 0, 255))
        self.assertEqual(tuple(v2_rai[0, 8]), (0, 0, 255, 255))
        self.assertEqual(tuple(v2_std[32, 16]), (255, 255, 0, 255))
        self.assertEqual(tuple(v2_rai[24, 16]), (255, 255, 0, 255))

        # v1 (80x72) raised shift: center col 0 sits at src x=8, row 1 (y=8) shifts up to output (0, 8)
        v1_frames = {
            "main": [0, 0, 80, 72],
            "eyeOpen": [96, 48, 32, 16],
            "eyeClosed": [96, 64, 32, 16],
            "mouthClosed": [0, 80, 32, 16],
        }
        fmt_v1 = np.zeros((112, 128), dtype=np.uint8)
        fmt_v1[0, 8] = 1
        fmt_v1[8, 8] = 2
        ts_v1 = render_portraits._pack_formatted_sheet_to_tileset(fmt_v1, v1_frames)
        v1_rai = np.asarray(render_portraits._assemble_tileset_portrait_80x72(ts_v1, pal, tsa_rai, 3, 4, raised=True))
        self.assertEqual(tuple(v1_rai[0, 8]), (0, 0, 255, 255))

        # 4. Real portrait rendering across both custom Grado (ODO, REVA) & shipped FE8 (AMELIA, DUESSEL, CORMAG)
        prenderer = render_portraits.CharacterPortraitRenderer(self.game)
        # Class-card portrait IDs ("0" tileset) must raise a clean RuntimeError, never FileNotFoundError
        with self.assertRaises(RuntimeError):
            prenderer.render_portrait_image(114)
        rendered_arrays: dict[str, np.ndarray] = {}
        for slug_k in ("AMELIA", "DUESSEL", "CORMAG", "ODO", "REVA"):
            pc = self.game.playable_by_slug[slug_k]
            arr = np.asarray(prenderer.render_portrait_image(pc.portrait_id))
            rendered_arrays[slug_k] = arr
            self.assertEqual(arr.shape, (72, 80, 4))
            # Transparent top corners (index 0 -> alpha 0) and rich opaque character bust pixels
            self.assertEqual(int(arr[0, 0, 3]), 0, f"{slug_k} top-left corner must be transparent")
            self.assertEqual(int(arr[0, 79, 3]), 0, f"{slug_k} top-right corner must be transparent")
            opaque = arr[arr[:, :, 3] == 255][:, :3]
            self.assertGreater(len(opaque), 1500, f"{slug_k} portrait appears empty")
            self.assertGreater(len(np.unique(opaque, axis=0)), 8, f"{slug_k} portrait lacks GBA palette richness")
        self.assertFalse(np.array_equal(rendered_arrays["AMELIA"], rendered_arrays["DUESSEL"]))
        self.assertFalse(np.array_equal(rendered_arrays["ODO"], rendered_arrays["REVA"]))

        # Negative control: rendering raised Amelia with Standard TSA changes pixel output measurably
        am_entry = prenderer.registry_by_pid[self.game.playable_by_slug["AMELIA"].portrait_id]
        from PIL import Image
        with Image.open(REPO_ROOT / "graphics/portrait" / f"{am_entry['img']}.png") as im:
            am_sheet = np.asarray(im)
        am_pal = render_portraits._load_agbpal_rgba(REPO_ROOT / "graphics/portrait" / f"{am_entry['pal']}.agbpal")
        am_wrong_std = np.asarray(render_portraits._assemble_tileset_portrait_80x72(
            am_sheet, am_pal, prenderer.tsa_standard, int(am_entry["xMouth"]), int(am_entry["yMouth"]), raised=False
        ))
        self.assertFalse(np.array_equal(rendered_arrays["AMELIA"], am_wrong_std))

    def test_original_8_full_face_animated_gifs_pixel_accuracy_and_negative_controls(self) -> None:
        import numpy as np
        from PIL import Image

        originals = [pc for pc in self.game.playable if pc.role == "original"]
        self.assertEqual(
            {pc.slug for pc in originals},
            {"ODO", "REVA", "REIN", "ELNA", "FALK", "PERRIN", "VERA", "HALRIC"},
        )

        # 1. All 3 locales embed all 8 animated GIFs on both Characters-Recruitment and Differences
        for slug in ("ZH", "EN", "JA"):
            rec_md = self.pages[f"Restoration-of-Grado-{slug}-Characters-Recruitment.md"]
            diff_md = self.pages[f"Restoration-of-Grado-{slug}-Differences.md"]
            for pc in originals:
                gif_rel = f"images/portraits/{pc.slug.lower()}_full.gif"
                self.assertIn(f"]({gif_rel})", rec_md, f"Missing {gif_rel} on {slug} Characters-Recruitment")
                self.assertIn(f"]({gif_rel})", diff_md, f"Missing {gif_rel} on {slug} Differences")

        # 2. Pixel-accurate 96x80 eye-blink and 3-frame talking mouth verification for all 8 original characters
        prenderer = render_portraits.CharacterPortraitRenderer(self.game)
        script = render_portraits.FULL_PORTRAIT_ANIMATION_SCRIPT
        idx_idle = script.index(("open", "closed", 550))
        idx_eye_half = script.index(("half", "closed", 50))
        idx_eye_closed = script.index(("closed", "closed", 50))
        idx_mouth_half = script.index(("open", "half", 90))
        idx_mouth_open = script.index(("open", "open", 110))
        idx_combined = script.index(("half", "half", 50))

        def expected_rgba_from_source(
            sheet: np.ndarray,
            pal_rgba: np.ndarray,
            spec: render_portraits._CustomPortraitSpec,
            eye_frame_key: str | None,
            mouth_frame_key: str,
        ) -> np.ndarray:
            mx, my, mw, mh = (int(v) for v in spec.frames["main"])
            out = (sheet[my : my + mh, mx : mx + mw] & 0xF).copy()
            out[:48, :16] = 0
            out[:48, 80:] = 0
            mfx, mfy, mfw, mfh = (int(v) for v in spec.frames[mouth_frame_key])
            mpatch = sheet[mfy : mfy + mfh, mfx : mfx + mfw] & 0xF
            mdx, mdy = spec.mouth_anchor[0] * 8, spec.mouth_anchor[1] * 8
            mreg = out[mdy : mdy + mfh, mdx : mdx + mfw]
            mreg[mpatch != 0] = mpatch[mpatch != 0]
            if eye_frame_key is not None:
                efx, efy, efw, efh = (int(v) for v in spec.frames[eye_frame_key])
                epatch = sheet[efy : efy + efh, efx : efx + efw] & 0xF
                edx, edy = spec.eye_anchor[0] * 8, spec.eye_anchor[1] * 8
                ereg = out[edy : edy + efh, edx : edx + efw]
                ereg[epatch != 0] = epatch[epatch != 0]
            return pal_rgba[out]

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            written_first = prenderer.render_original_animated_full_portraits(tdir / "run1")
            written_second = prenderer.render_original_animated_full_portraits(tdir / "run2")
            self.assertEqual(set(written_first.keys()), {pc.slug for pc in originals})

            for pc in originals:
                p1 = written_first[pc.slug]
                p2 = written_second[pc.slug]
                # Byte-for-byte deterministic GIF output
                self.assertEqual(p1.read_bytes(), p2.read_bytes(), f"Non-deterministic GIF for {pc.slug}")

                spec = prenderer.custom_by_pid[pc.portrait_id]
                src_sheet, src_pal = prenderer._load_custom_sheet_and_palette(spec)
                ex0, ey0 = spec.eye_anchor[0] * 8, spec.eye_anchor[1] * 8
                mx0, my0 = spec.mouth_anchor[0] * 8, spec.mouth_anchor[1] * 8

                with Image.open(p1) as gim:
                    self.assertEqual(gim.size, (96, 80))
                    self.assertTrue(getattr(gim, "is_animated", False))
                    self.assertEqual(gim.n_frames, len(script))
                    frames_rgba: list[np.ndarray] = []
                    decoded_durations: list[int] = []
                    for fi in range(gim.n_frames):
                        gim.seek(fi)
                        decoded_durations.append(int(gim.info.get("duration", 0)))
                        frames_rgba.append(np.asarray(gim.convert("RGBA")))

                # Verify decoded GIF durations match FE8 3-tick (~50 ms) blink and script cadence exactly
                self.assertEqual(
                    decoded_durations,
                    [dur for _, _, dur in script],
                    f"{pc.slug} decoded GIF frame durations drifted",
                )

                idle = frames_rgba[idx_idle]
                eye_half = frames_rgba[idx_eye_half]
                eye_closed = frames_rgba[idx_eye_closed]
                mouth_half = frames_rgba[idx_mouth_half]
                mouth_open = frames_rgba[idx_mouth_open]
                combined = frames_rgba[idx_combined]

                # Exact pixel match against independently composited source patches (catches swapped states)
                exp_idle = expected_rgba_from_source(src_sheet, src_pal, spec, None, "mouthClosed")
                exp_eye_half = expected_rgba_from_source(src_sheet, src_pal, spec, "eyeOpen", "mouthClosed")
                exp_eye_closed = expected_rgba_from_source(src_sheet, src_pal, spec, "eyeClosed", "mouthClosed")
                exp_mouth_half = expected_rgba_from_source(src_sheet, src_pal, spec, None, "mouthHalf")
                exp_mouth_open = expected_rgba_from_source(src_sheet, src_pal, spec, None, "mouthOpen")
                exp_combined = expected_rgba_from_source(src_sheet, src_pal, spec, "eyeOpen", "mouthHalf")

                for label, actual, expected in (
                    ("idle", idle, exp_idle),
                    ("eye_half", eye_half, exp_eye_half),
                    ("eye_closed", eye_closed, exp_eye_closed),
                    ("mouth_half", mouth_half, exp_mouth_half),
                    ("mouth_open", mouth_open, exp_mouth_open),
                    ("combined_half_half", combined, exp_combined),
                ):
                    # Compare RGB on opaque pixels and exact alpha everywhere (GIF transparency index 0 clears RGB)
                    self.assertTrue(
                        np.array_equal(actual[:, :, 3], expected[:, :, 3]),
                        f"{pc.slug} {label} alpha mask mismatch against source patches",
                    )
                    opaque_mask = expected[:, :, 3] == 255
                    self.assertTrue(
                        np.array_equal(actual[opaque_mask, :3], expected[opaque_mask, :3]),
                        f"{pc.slug} {label} RGB mismatch against source patches",
                    )

                # Upper shoulder corners (outside gSprite_Face96x96) must be transparent (alpha == 0)
                self.assertTrue(np.all(idle[:48, :16, 3] == 0), f"{pc.slug} upper-left corner not transparent")
                self.assertTrue(np.all(idle[:48, 80:, 3] == 0), f"{pc.slug} upper-right corner not transparent")
                # Lower bust must have rich opaque pixels
                opaque_rgb = idle[idle[:, :, 3] == 255][:, :3]
                self.assertGreater(len(opaque_rgb), 2000, f"{pc.slug} full portrait appears empty")
                self.assertGreater(len(np.unique(opaque_rgb, axis=0)), 8, f"{pc.slug} lacks palette richness")

                # Eye-blink diffs must occur strictly inside the 32x16 eye anchor rectangle
                eye_mask = np.zeros((80, 96), dtype=bool)
                eye_mask[ey0 : ey0 + 16, ex0 : ex0 + 32] = True
                diff_eh = np.any(idle != eye_half, axis=-1)
                diff_ec = np.any(idle != eye_closed, axis=-1)
                diff_eh_ec = np.any(eye_half != eye_closed, axis=-1)
                self.assertGreater(int(diff_eh[eye_mask].sum()), 0, f"{pc.slug} half-blink missing eye change")
                self.assertGreater(int(diff_ec[eye_mask].sum()), 0, f"{pc.slug} full-blink missing eye change")
                self.assertGreater(int(diff_eh_ec[eye_mask].sum()), 0, f"{pc.slug} half vs full blink identical")
                self.assertEqual(int(diff_eh[~eye_mask].sum()), 0, f"{pc.slug} half-blink leaked outside eye rect")
                self.assertEqual(int(diff_ec[~eye_mask].sum()), 0, f"{pc.slug} full-blink leaked outside eye rect")

                # Mouth-talking diffs must occur strictly inside the 32x16 mouth anchor rectangle
                mouth_mask = np.zeros((80, 96), dtype=bool)
                mouth_mask[my0 : my0 + 16, mx0 : mx0 + 32] = True
                diff_mh = np.any(idle != mouth_half, axis=-1)
                diff_mo = np.any(idle != mouth_open, axis=-1)
                diff_mh_mo = np.any(mouth_half != mouth_open, axis=-1)
                self.assertGreater(int(diff_mh[mouth_mask].sum()), 0, f"{pc.slug} half-mouth missing mouth change")
                self.assertGreater(int(diff_mo[mouth_mask].sum()), 0, f"{pc.slug} open-mouth missing mouth change")
                self.assertGreater(int(diff_mh_mo[mouth_mask].sum()), 0, f"{pc.slug} half vs open mouth identical")
                self.assertEqual(int(diff_mh[~mouth_mask].sum()), 0, f"{pc.slug} half-mouth leaked outside mouth rect")
                self.assertEqual(int(diff_mo[~mouth_mask].sum()), 0, f"{pc.slug} open-mouth leaked outside mouth rect")

        # 3. Negative controls: missing GIF link or non-original GIF link fails validation
        mut_drop_diff = dict(self.pages)
        mut_drop_diff["Restoration-of-Grado-EN-Differences.md"] = mut_drop_diff[
            "Restoration-of-Grado-EN-Differences.md"
        ].replace("images/portraits/reva_full.gif", "")
        errs = generate_wiki.validate_pages(mut_drop_diff, self.game)
        self.assertTrue(any("missing animated full-face GIF images/portraits/reva_full.gif" in e for e in errs))

        mut_drop_rec = dict(self.pages)
        mut_drop_rec["Restoration-of-Grado-ZH-Characters-Recruitment.md"] = mut_drop_rec[
            "Restoration-of-Grado-ZH-Characters-Recruitment.md"
        ].replace("images/portraits/odo_full.gif", "")
        errs = generate_wiki.validate_pages(mut_drop_rec, self.game)
        self.assertTrue(any("missing animated full-face GIF images/portraits/odo_full.gif" in e for e in errs))

        mut_bad_gif = dict(self.pages)
        mut_bad_gif["Restoration-of-Grado-EN-Differences.md"] += "\n![Bad](images/portraits/amelia_full.gif)\n"
        errs = generate_wiki.validate_pages(mut_bad_gif, self.game)
        self.assertTrue(any("unexpected image link" in e for e in errs))

        # Requesting an animated full-face GIF for a non-custom portrait ID raises cleanly
        with self.assertRaises(RuntimeError):
            prenderer.render_full_portrait_frames(self.game.playable_by_slug["AMELIA"].portrait_id)

    def test_per_chapter_story_pages_coverage_parsing_ordering_and_negative_controls(self) -> None:
        """TC-GRADO-WIKI-STORY-001: separate trilingual per-chapter story/dialogue pages generated from source (#713)."""
        import copy

        # 1. All 66 standalone story pages exist in wiki_slugs and build_all_pages, strictly separate from walkthroughs
        all_slugs = wiki_slugs.all_grado_wiki_slugs()
        self.assertEqual(len(all_slugs), 171)
        self.assertEqual(story_script.unmapped_speakers(self.game), [])

        story_files = [fn for fn in self.pages if fn.endswith("-Story.md")]
        self.assertEqual(len(story_files), 66)

        for loc, loc_slug in (("zh-Hans", "ZH"), ("en", "EN"), ("ja", "JA")):
            portal_md = self.pages[f"Restoration-of-Grado-{loc_slug}.md"]
            for idx, ch in enumerate(self.game.chapters):
                walk_slug = f"Restoration-of-Grado-{loc_slug}-{ch.slug}"
                story_slug = f"Restoration-of-Grado-{loc_slug}-{ch.slug}-Story"
                self.assertIn(story_slug, all_slugs)
                walk_md = self.pages[f"{walk_slug}.md"]
                story_md = self.pages[f"{story_slug}.md"]

                # Portal and walkthrough reciprocally link to the separate story page; walkthrough stays clean
                self.assertIn(f"]({story_slug})", portal_md)
                self.assertIn(f"]({story_slug})", walk_md)
                self.assertIn(f"]({walk_slug})", story_md)
                self.assertNotIn("`SCN-CH00-OPEN-01`", walk_md)

                # Previous/Next story navigation
                if idx > 0:
                    prev_story = f"Restoration-of-Grado-{loc_slug}-{self.game.chapters[idx - 1].slug}-Story"
                    self.assertIn(f"]({prev_story})", story_md)
                if idx + 1 < len(self.game.chapters):
                    next_story = f"Restoration-of-Grado-{loc_slug}-{self.game.chapters[idx + 1].slug}-Story"
                    self.assertIn(f"]({next_story})", story_md)

                # 100% lossless, duplicate-free coverage of chapter segments with zero raw control-tag leakage
                self.assertIsNone(story_script.RAW_CONTROL_TAG_RE.search(story_md))
                segs = story_script.chapter_story_segments(self.game, ch.key)
                self.assertGreater(len(segs), 0, f"{ch.key} should have story segments")
                for seg in segs:
                    sid = seg["segment_id"]
                    self.assertEqual(
                        story_md.count(f"`{sid}`"),
                        1,
                        f"{story_slug}.md must render `{sid}` exactly once",
                    )

                # CommonMark right-flanking bold check: no trailing space before closing ** on speaker lines
                for ln in story_md.splitlines():
                    if ln.startswith("**"):
                        self.assertNotRegex(ln, r"^\*\*[^*]+\s+\*\*", f"Broken CommonMark bold on {story_slug}: {ln}")

            # Chronological ordering on Ch00-Story and ChFinal-Story
            ch00_story = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch00-Story.md"]
            ch00_seq = (
                "`SCN-WM-PROLOGUE-OP`",
                "`SCN-CH00-OPEN-01.INTRO_NARRATION`",
                "`SCN-CH00-OPEN-01`",
                "`SCN-CH00-REINFORCE-WARN`",
                "`SCN-CH00-REINFORCE-WARN.NARRATION`",
                "`SCN-CH00-BOSS-AGGRO`",
                "`SCN-CH00-BATTLE-RAIDER.AMELIA`",
                "`SCN-CH00-END-01.PART1`",
                "`SCN-WM-CH00.PART1`",
            )
            ch00_positions = [ch00_story.index(tok) for tok in ch00_seq]
            self.assertEqual(ch00_positions, sorted(ch00_positions), f"Ch00 story order wrong in {loc_slug}")

            chf_story = self.pages[f"Restoration-of-Grado-{loc_slug}-ChFinal-Story.md"]
            chf_seq = (
                "`SCN-CHFINAL-OPEN-01-NARRATION`",
                "`SCN-CHFINAL-WAVE-WITNESS`",
                "`SCN-CHFINAL-BATTLE-DREAM-AMELIA`",
                "`SCN-CHFINAL-END-CENTRAL`",
                "`SCN-ENDING-CENTRAL-OPEN`",
                "`SCN-ENDING-AUTONOMY-OPEN`",
                "`SCN-ENDING-FOREIGN-OPEN`",
                "`SCN-ENDING-RECKONING-OPEN`",
                "`SCN-ENDING-RODERICH-KILLED`",
                "`END-SOLO-AMELIA`",
                "`END-PAIR-SUP-001`",
            )
            chf_positions = [chf_story.index(tok) for tok in chf_seq]
            self.assertEqual(chf_positions, sorted(chf_positions), f"ChFinal story order wrong in {loc_slug}")

            # 1a. [NL2][NL] splits explicitly separated narration paragraphs in SCN-WM-PROLOGUE-OP (12 paragraphs)
            wm_sec = ch00_story.split("### `SCN-WM-PROLOGUE-OP`")[1].split("\n## ")[0]
            wm_paras = [ln for ln in wm_sec.splitlines() if ln.startswith("> ")]
            self.assertEqual(len(wm_paras), 12, f"Expected 12 paragraphs in SCN-WM-PROLOGUE-OP ({loc_slug})")

            # 1b. Zero leaked or mismatched inline `<SpeakerName>:` / `<SpeakerName>：` prefixes across ALL 22 chapters
            all_spk_names = [
                story_script.resolve_speaker_name(self.game, spk, loc)
                for spk in self.game.resolver.bindings["speakers"]
                if spk not in ("NARRATION", "SYSTEM")
            ]
            for ch in self.game.chapters:
                story_md = self.pages[f"Restoration-of-Grado-{loc_slug}-{ch.slug}-Story.md"]
                for ln in story_md.splitlines():
                    m_spk = re.match(r"^\*\*([^*]+?)[：:]\*\*\s+(.+)$", ln)
                    if not m_spk:
                        continue
                    body = m_spk.group(2)
                    for nm in all_spk_names:
                        self.assertFalse(
                            body.startswith(f"{nm}:") or body.startswith(f"{nm}："),
                            f"Leaked/mismatched inline speaker prefix on {ch.slug} ({loc_slug}): {ln}",
                        )

            # Spot-check Ch.17/18/18x double-loaded portrait opening speaker attribution
            duessel_nm = self.game.playable_by_slug["DUESSEL"].names[loc]
            cormag_nm = self.game.playable_by_slug["CORMAG"].names[loc]
            amelia_nm = self.game.playable_by_slug["AMELIA"].names[loc]
            knoll_nm = self.game.playable_by_slug["KNOLL"].names[loc]
            colon = story_script.STORY_LABELS[loc]["colon"]

            ch17_open_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch17-Story.md"].split(
                "`SCN-CH17-OPEN-01-TALK`"
            )[1].split("\n## ")[0]
            self.assertLess(ch17_open_blk.index(f"**{duessel_nm}{colon}**"), ch17_open_blk.index(f"**{cormag_nm}{colon}**"))

            ch18_open_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch18-Story.md"].split(
                "`SCN-CH18-OPEN-01-TALK`"
            )[1].split("\n## ")[0]
            self.assertLess(ch18_open_blk.index(f"**{duessel_nm}{colon}**"), ch18_open_blk.index(f"**{amelia_nm}{colon}**"))

            ch18x_open_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch18x-Story.md"].split(
                "`SCN-CH18X-OPEN-01-TALK`"
            )[1].split("\n## ")[0]
            self.assertLess(ch18x_open_blk.index(f"**{knoll_nm}{colon}**"), ch18x_open_blk.index(f"**{amelia_nm}{colon}**"))

            # 1c. Ch.02 ordering: prompt before labels/confirmations, Odo talk contiguous before Perrin, PART10 after branches
            ch02_story = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch02-Story.md"]
            ch02_talk_seq = (
                "`SCN-CH02-TALK-ODO.DUESSEL`",
                "`SCN-CH02-TALK-ODO.AMELIA`",
                "`SCN-CH02-TALK-ODO.PART3`",
                "`UI-NOTICE-SCN-CH02-TALK-ODO`",
                "`SCN-CH02-TALK-PERRIN.AMELIA`",
                "`SCN-CH02-TALK-PERRIN.DUESSEL`",
                "`SCN-CH02-TALK-PERRIN.PART3`",
                "`UI-NOTICE-SCN-CH02-TALK-PERRIN`",
            )
            self.assertEqual([ch02_story.index(t) for t in ch02_talk_seq], sorted(ch02_story.index(t) for t in ch02_talk_seq))

            ch02_choice_seq = (
                "`SCN-CH02-CHOICE-LEGITIMACY.PART1`",
                "`SCN-CH02-CHOICE-LEGITIMACY.DUESSEL_ACTIVE`",
                "`CHOICE-CH02-LEGITIMACY.CENTRAL.LABEL`",
                "`CHOICE-CH02-LEGITIMACY.CENTRAL.CONFIRM`",
                "`SCN-CH02-CHOICE-LEGITIMACY.OUTCOME_CENTRAL`",
            )
            self.assertEqual([ch02_story.index(t) for t in ch02_choice_seq], sorted(ch02_story.index(t) for t in ch02_choice_seq))

            ch02_end_seq = (
                "`SCN-CH02-END-01.PART1`",
                "`SCN-CH02-END-01.DUESSEL_ACTIVE`",
                "`SCN-CH02-END-01.INGRID_ALIVE_CENTRAL`",
                "`SCN-CH02-END-01.PART10`",
                "`SCN-WM-CH02.PART1`",
            )
            self.assertEqual([ch02_story.index(t) for t in ch02_end_seq], sorted(ch02_story.index(t) for t in ch02_end_seq))

            # 1d. Ch.15 dual choice completes MED decision completely before DATA decision
            ch15_story = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch15-Story.md"]
            ch15_choice_seq = (
                "`SCN-CH15-CHOICE-MED-PROMPT`",
                "`CHOICE-CH15-MED-FULL-LABEL`",
                "`SCN-CH15-CHOICE-MED-FULL-CONFIRM`",
                "`SCN-CH15-CHOICE-MED-FULL`",
                "`SCN-CH15-CHOICE-DATA-PROMPT`",
                "`CHOICE-CH15-DATA-SURRENDER-LABEL`",
                "`SCN-CH15-CHOICE-DATA-SURRENDER-CONFIRM`",
                "`SCN-CH15-CHOICE-DATA-SURRENDER`",
            )
            self.assertEqual([ch15_story.index(t) for t in ch15_choice_seq], sorted(ch15_story.index(t) for t in ch15_choice_seq))

            # 1e. Opening membership derived from live beginningSceneEvents (Ch.13, Ch.06, Ch.08, Ch.11, Ch.12, Ch.15, Ch.16)
            #     and Ending membership derived from live endingSceneEvents (Ch.17 Duessel stand before End-01)
            ch13_story = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch13-Story.md"]
            ch13_open_sec = ch13_story.split(f"## {story_script.SECTION_TITLES['opening'][loc]}")[1].split("\n## ")[0]
            ch13_open_seq = (
                "`SCN-CH13-OPEN-01-NARRATION`",
                "`SCN-CH13-TANA-JOIN`",
                "`SCN-CH13-OPEN-01-TALK`",
                "`SCN-CH13-JOIN-TANA`",
                "`UI-NOTICE-CH13-JOIN-TANA`",
            )
            self.assertEqual([ch13_open_sec.index(t) for t in ch13_open_seq], sorted(ch13_open_sec.index(t) for t in ch13_open_seq))

            for ch_slug_check, expected_open_sid in (
                ("Ch06", "SCN-CH06-JOIN-ENVOYS"),
                ("Ch08", "SCN-CH08-JOIN-MERCS"),
                ("Ch08", "SCN-CH08-OPEN-TREASURE-HINT"),
                ("Ch11", "SCN-CH11-RENAIS-SUBSIDY"),
                ("Ch12", "SCN-CH12-JOIN-MAGES"),
                ("Ch15", "SCN-CH15-JOIN-RAUSTEN"),
                ("Ch16", "SCN-CH16-WYVERN-BONUS"),
            ):
                chk_md = self.pages[f"Restoration-of-Grado-{loc_slug}-{ch_slug_check}-Story.md"]
                open_sec = chk_md.split(f"## {story_script.SECTION_TITLES['opening'][loc]}")[1].split("\n## ")[0]
                self.assertIn(f"`{expected_open_sid}`", open_sec, f"{expected_open_sid} missing from {ch_slug_check} Opening ({loc_slug})")

            ch08_story = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch08-Story.md"]
            ch08_open_sec = ch08_story.split(f"## {story_script.SECTION_TITLES['opening'][loc]}")[1].split("\n## ")[0]
            self.assertLess(
                ch08_open_sec.index("`UI-NOTICE-CH08-JOIN-MERCS`"),
                ch08_open_sec.index("`SCN-CH08-OPEN-TREASURE-HINT`"),
            )

            ch17_story = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch17-Story.md"]
            ch17_battle_sec = ch17_story.split(f"## {story_script.SECTION_TITLES['battle_defeat'][loc]}")[1].split("\n## ")[0]
            self.assertLess(ch17_battle_sec.index("`SCN-CH17-CORMAG-GLEN`"), ch17_battle_sec.index("`SCN-CH17-RODERICH-WITHDRAW`"))
            ch17_end_sec = ch17_story.split(
                f"## {story_script.SECTION_TITLES['ending'][loc]}"
            )[1]
            self.assertLess(ch17_end_sec.index("`SCN-CH17-DUESSEL-STAND`"), ch17_end_sec.index("`SCN-CH17-END-01`"))

            # 1f. Live C event-guard enrichment covers null-condition and survivor-tiered branches across chapters
            cond_hdr = f"**{story_script.STORY_LABELS[loc]['cond_label']}{colon}**"
            for ch_slug_c, sid_c, expected_token in (
                ("Ch00", "SCN-CH00-END-01.CORTEGE_INTACT", "GradoCh00_SlotCCortegeSurvivors == 3"),
                ("Ch00", "SCN-CH00-END-01.CORTEGE_PARTIAL", "1 <= GradoCh00_SlotCCortegeSurvivors <= 2"),
                ("Ch00", "SCN-CH00-END-01.DUESSEL_ABSENT", "GradoCh00_IsDuesselActive() == 0"),
                ("Ch01", "SCN-CH01-OPEN-01.DUESSEL_ACTIVE", "GradoCh01_IsDuesselActive() == 1"),
                ("Ch01", "SCN-CH01-OPEN-01.NATASHA_ACTIVE", "GradoCh01_IsNatashaActive() == 1"),
                ("Ch01", "SCN-CH01-END-01.DUESSEL_RETIRED", "GradoCh01_IsDuesselActive() == 0"),
                ("Ch01", "SCN-CH01-BATTLE-GARR.AMELIA", amelia_nm),
                ("Ch02", "SCN-CH02-OPEN-01.DUESSEL_RETIRED", "GradoCh02_IsDuesselActive() == 0"),
                ("Ch02", "SCN-CH02-RETREAT-DUESSEL", self.game.resolver.text_segment("UI-NAME-NPC-CH02-INGRID", loc)),
                ("Ch03", "SCN-CH03-OPEN-01.LOCAL", "GRADO_STATE_LEGITIMACY = 3"),
                ("Ch04", "SCN-CH04-END-01.HIGH", "GRADO_FLAG_CH04_EVAC_COUNT >= 3"),
                ("Ch05", "SCN-CH05-END-01.UNLOCKED", "GRADO_FLAG_CH05X_OPEN = 1"),
                ("Ch06", "SCN-CH06-CHOICE-RENAIS.FULL", "GRADO_STATE_RENAIS = 1"),
                ("Ch07", "SCN-CH07-OPEN-01.TALK_CORMAG_RETIRED", "GradoCh07_IsCormagActive() == 0"),
                ("Ch11", "SCN-CH11-RENAIS-SUBSIDY", "GRADO_STATE_RENAIS = 1"),
                ("Ch11", "SCN-CH11-CHOICE-RATION.CAPITAL", "GRADO_STATE_RATION = 1"),
                ("Ch11", "SCN-CH11-CHOICE-RATION.FRONTIER", "GRADO_STATE_RATION = 2"),
                ("Ch11", "SCN-CH11-CHOICE-RATION.EVEN", "GRADO_STATE_RATION = 3"),
                ("Ch15", "SCN-CH15-CHOICE-MED-FULL", "GRADO_STATE_RAUSTEN_MED = 1"),
                ("Ch15", "SCN-CH15-CHOICE-MED-LIMITED", "GRADO_STATE_RAUSTEN_MED = 2"),
                ("Ch15", "SCN-CH15-CHOICE-MED-REFUSE", "GRADO_STATE_RAUSTEN_MED = 3"),
                ("Ch15", "SCN-CH15-CHOICE-DATA-RETAIN", "GRADO_STATE_RAUSTEN_DATA = 3"),
                ("Ch16", "SCN-CH16-WYVERN-BONUS", "GRADO_STATE_WYVERN = 1"),
                ("Ch18x", "SCN-CH18X-RESP-DUESSEL", "GradoCh18x_IsCompanionPresent(GRADO_CHAR_DUESSEL) == 1"),
                ("Ch18x", "SCN-CH18X-RESP-DUESSEL-ABSENT", "GradoCh18x_IsCompanionPresent(GRADO_CHAR_DUESSEL) == 0"),
                ("Ch18x", "SCN-CH18X-RESP-KNOLL-ABSENT", "GradoCh18x_IsCompanionPresent(GRADO_CHAR_KNOLL) == 0"),
                ("Ch18x", "SCN-CH18X-RESP-CORMAG-ABSENT", "GradoCh18x_IsCompanionPresent(GRADO_CHAR_CORMAG) == 0"),
                ("Ch18x", "SCN-CH18X-RESP-NATASHA-ABSENT", "GradoCh18x_IsCompanionPresent(GRADO_CHAR_NATASHA) == 0"),
                ("ChFinal", "SCN-ENDING-CENTRAL-TRANSITION-SMOOTH", "GRADO_FLAG_CH18_TRANSITION_SMOOTH == 1"),
                ("ChFinal", "SCN-ENDING-CENTRAL-RODERICH-CAPTURED", "GRADO_STATE_RODERICH == 2"),
                ("ChFinal", "SCN-ENDING-LUND-EXPOSED", "GRADO_STATE_LUND == 1"),
                ("ChFinal", "SCN-ENDING-LUND-RESCUED", "GRADO_STATE_LUND == 2"),
            ):
                blk_md = self.pages[f"Restoration-of-Grado-{loc_slug}-{ch_slug_c}-Story.md"]
                seg_blk = blk_md.split(f"`{sid_c}`")[1].split("\n### ")[0].split("\n#### ")[0]
                self.assertIn(cond_hdr, seg_blk, f"{sid_c} missing condition line in {loc_slug}")
                self.assertIn(expected_token, seg_blk, f"{sid_c} missing live guard {expected_token} in {loc_slug}")

            # 1g. Verify accuracy invariants:
            # - Ch.01/Ch.02 Duessel & Ch.07 Cormag unavailability branches reconcile with live availability helpers
            #   (never retaining coarser retirement-only GRADO_STATE_RETREAT_* = 1 alongside Is*Active() == 0)
            for ch_u, sid_u, bad_ret in (
                ("Ch01", "SCN-CH01-END-01.DUESSEL_RETIRED", "GRADO_STATE_RETREAT_DUESSEL = 1"),
                ("Ch02", "SCN-CH02-OPEN-01.DUESSEL_RETIRED", "GRADO_STATE_RETREAT_DUESSEL = 1"),
                ("Ch07", "SCN-CH07-OPEN-01.TALK_CORMAG_RETIRED", "GRADO_STATE_RETREAT_CORMAG = 1"),
            ):
                u_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-{ch_u}-Story.md"].split(
                    f"`{sid_u}`"
                )[1].split("\n### ")[0]
                self.assertNotIn(bad_ret, u_blk, f"{sid_u} retained coarser retirement-only predicate in {loc_slug}")

            # - Ch.18x absence uses companion presence (never false retirement-only GRADO_STATE_RETREAT_* = 1)
            ch18x_absent_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch18x-Story.md"].split(
                "`SCN-CH18X-RESP-DUESSEL-ABSENT`"
            )[1].split("\n### ")[0]
            self.assertNotIn("GRADO_STATE_RETREAT_DUESSEL = 1", ch18x_absent_blk)

            # - Ch.Final GRADO_STATE_LUND == 2 describes Lund escaping (not Elwin rescued)
            lund2_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-ChFinal-Story.md"].split(
                "`SCN-ENDING-LUND-RESCUED`"
            )[1].split("\n#### ")[0]
            self.assertNotIn("Elwin rescued", lund2_blk)
            self.assertNotIn("埃尔文获救", lund2_blk)
            self.assertNotIn("エルウィン救出", lund2_blk)

            # - Alternative trigger paths: Ch.03 Baldric withdraw and Ch.02 armory notice omit incomplete global guards;
            #   Ch.10 SEALED preserves BOTH paths with OR
            ch03_baldric_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch03-Story.md"].split(
                "`SCN-CH03-BALDRIC-WITHDRAW`"
            )[1].split("\n### ")[0]
            self.assertNotIn(cond_hdr, ch03_baldric_blk)

            ch02_armory_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch02-Story.md"].split(
                "`UI-NOTICE-CH02-ARMORY-OPEN`"
            )[1].split("\n### ")[0]
            self.assertNotIn(cond_hdr, ch02_armory_blk)

            ch10_sealed_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch10-Story.md"].split(
                "`SCN-CH10-CHOICE-TRUTH.SEALED`"
            )[1].split("\n### ")[0]
            self.assertIn("GradoCh10_SlotCAliveWitnesses == 0", ch10_sealed_blk)
            self.assertIn("GRADO_STATE_TRUTH = 3", ch10_sealed_blk)
            self.assertIn(story_script.STORY_LABELS[loc]["or_join"], ch10_sealed_blk)

            # - Enclosing guard conjunction: Ch.07 TalkFalk fail branches require non-Cormag visitor AND Cormag state
            other_ally_lbl = story_script.GENERIC_SPEAKER_NAMES["ANY_OTHER_ALLY"][loc]
            ch07_fail_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch07-Story.md"].split(
                "`SCN-CH07-TALK-FALK-FAIL`"
            )[1].split("\n### ")[0]
            self.assertIn(other_ally_lbl, ch07_fail_blk)
            self.assertIn("GRADO_STATE_RETREAT_CORMAG = 0", ch07_fail_blk)

            ch07_fail_ret_blk = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch07-Story.md"].split(
                "`SCN-CH07-TALK-FALK-FAIL.CORMAG_RETIRED`"
            )[1].split("\n### ")[0]
            self.assertIn(other_ally_lbl, ch07_fail_ret_blk)
            self.assertIn("GRADO_STATE_RETREAT_CORMAG = 1", ch07_fail_ret_blk)

            # - Live-event ordering in mid_events has zero inversions vs C script order (spot-check Ch.05x, Ch.12, Ch.16, Ch.18x)
            ch05x_story = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch05x-Story.md"]
            self.assertLess(ch05x_story.index("`SCN-CH05X-LETTER-A`"), ch05x_story.index("`SCN-CH05X-LETTER-B`"))
            self.assertLess(ch05x_story.index("`SCN-CH05X-LETTER-B`"), ch05x_story.index("`SCN-CH05X-OMEN-PERSUADE`"))

            ch18x_story = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch18x-Story.md"]
            self.assertLess(ch18x_story.index("`SCN-CH18X-RESP-AMELIA`"), ch18x_story.index("`SCN-CH18X-CHEST`"))

            ch16_story = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch16-Story.md"]
            ch16_mid_sec = ch16_story.split(f"## {story_script.SECTION_TITLES['mid_events'][loc]}")[1].split("\n## ")[0]
            self.assertIn("`SCN-CH16-CITY-REVEALED`", ch16_mid_sec)
            self.assertLess(ch16_mid_sec.index("`SCN-CH16-QUAKE-WARN`"), ch16_mid_sec.index("`SCN-CH16-CITY-REVEALED`"))
            self.assertLess(ch16_mid_sec.index("`SCN-CH16-CITY-REVEALED`"), ch16_mid_sec.index("`SCN-CH16-ARMORY`"))
            self.assertLess(ch16_mid_sec.index("`SCN-CH16-ARMORY`"), ch16_mid_sec.index("`SCN-CH16-CHEST`"))

            # CH-11 Renais Courier speaker resolves to localized name (not raw NPC-RENAIS-COURIER)
            ch11_story = self.pages[f"Restoration-of-Grado-{loc_slug}-Ch11-Story.md"]
            self.assertNotIn("NPC-RENAIS-COURIER", ch11_story)
            self.assertIn(story_script.GENERIC_SPEAKER_NAMES["NPC-RENAIS-COURIER"][loc], ch11_story)

        # 2. Direct parser unit checks: [NL2][NL], slot switching, double-loaded portrait attribution, Move, ClearFace, BreakTalk, pause tags, FID disambiguation
        speakers = self.game.resolver.bindings["speakers"]
        resolve_en = lambda spk: story_script.resolve_speaker_name(self.game, spk, "en")
        nl2_turns = story_script.parse_fe8_script("First para.[A][NL2][NL]Second para.[A][X]", "en", speakers, ["NARRATION"], resolve_en)
        self.assertEqual(nl2_turns, [story_script.ScriptTurn(None, None, ("First para.", "Second para."))])

        # Eye-expression controls ([OpenEyes]) preserve active speaker; printable FE8 tokens decode losslessly
        eye_turns = story_script.parse_fe8_script(
            "[OpenMidLeft][LoadFace][FID_Amelia]First.[A][OpenEyes]Second.[A][X]",
            "en",
            speakers,
            ["CHAR-AMELIA"],
            resolve_en,
        )
        self.assertEqual([(t.speaker_id, t.paragraphs) for t in eye_turns], [
            ("CHAR-AMELIA", ("First. Second.",)),
        ])

        print_turns = story_script.parse_fe8_script(
            "[OpenMidLeft][LoadFace][FID_Amelia][LQuote]Caf[AccentedE] [HASH]1[RQuote][A][X]",
            "en",
            speakers,
            ["CHAR-AMELIA"],
            resolve_en,
        )
        self.assertEqual([(t.speaker_id, t.paragraphs) for t in print_turns], [
            ("CHAR-AMELIA", ("“Café #1”",)),
        ])

        # Moving onto an occupied slot swaps portraits (FE8 TalkMoveFace semantics)
        swap_turns = story_script.parse_fe8_script(
            "[OpenMidLeft][LoadFace][FID_Amelia][OpenMidRight][LoadFace][FID_Knoll]"
            "[OpenMidLeft]Amelia left.[A][MoveMidRight]Amelia moved right.[A]"
            "[OpenMidLeft]Knoll swapped left.[A][X]",
            "en",
            speakers,
            ["CHAR-AMELIA", "CHAR-KNOLL"],
            resolve_en,
        )
        self.assertEqual([(t.speaker_id, t.paragraphs) for t in swap_turns], [
            ("CHAR-AMELIA", ("Amelia left.",)),
            ("CHAR-AMELIA", ("Amelia moved right.",)),
            ("CHAR-KNOLL", ("Knoll swapped left.",)),
        ])

        raw_double_load = (
            "[OpenMidLeft][LoadFace][FID_Duessel][OpenMidRight][LoadFace][FID_Cormag]"
            "Duessel: First speaker line.[A][NL][OpenMidRight]Cormag: Second speaker line.[A][X]"
        )
        dbl_turns = story_script.parse_fe8_script(raw_double_load, "en", speakers, ["CHAR-DUESSEL", "CHAR-CORMAG"], resolve_en)
        self.assertEqual([(t.speaker_id, t.paragraphs) for t in dbl_turns], [
            ("CHAR-DUESSEL", ("First speaker line.",)),
            ("CHAR-CORMAG", ("Second speaker line.",)),
        ])

        raw_slot_test = (
            "[OpenMidLeft][LoadFace][FID_Amelia][OpenMidRight][LoadFace][FID_Knoll]"
            "Knoll: First line[NL]continued.[....][A][OpenMidLeft]Amelia: Reply here.[A]"
            "[MoveFarLeft]Moved line.[A][ClearFace][BreakTalk]Narration after clear.[A][X]"
        )
        turns = story_script.parse_fe8_script(raw_slot_test, "en", speakers, ["CHAR-AMELIA", "CHAR-KNOLL"], resolve_en)
        self.assertEqual([(t.speaker_id, t.paragraphs) for t in turns], [
            ("CHAR-KNOLL", ("First line continued.",)),
            ("CHAR-AMELIA", ("Reply here.",)),
            ("CHAR-AMELIA", ("Moved line.",)),
            (None, ("Narration after clear.",)),
        ])

        # FID_VillagerMan2 disambiguates between NPC-MERCHANT and NPC-CITIZEN via segment speakers
        raw_man2 = "[OpenMidRight][LoadFace][FID_VillagerMan2]Shop stock ready.[A][X]"
        t_merch = story_script.parse_fe8_script(raw_man2, "en", speakers, ["NPC-MERCHANT"], resolve_en)
        t_cit = story_script.parse_fe8_script(raw_man2, "en", speakers, ["NPC-CITIZEN"], resolve_en)
        self.assertEqual(t_merch[0].speaker_id, "NPC-MERCHANT")
        self.assertEqual(t_cit[0].speaker_id, "NPC-CITIZEN")

        # 2b. Zero contradictory all_of predicates across all 22 chapters
        bq_guards = story_script._extract_battle_quote_guards(self.game)
        for ch in self.game.chapters:
            ctx_ch = story_script._analyze_chapter_c_scripts(self.game, ch, bq_guards)
            for seg in story_script.chapter_story_segments(self.game, ch.key):
                eff = story_script.effective_condition(seg, ctx_ch)
                if not eff:
                    continue
                paths = eff["predicates"] if eff.get("kind") == "any_of" else [eff]
                for path in paths:
                    seen_fields: dict[str, tuple[object, object]] = {}
                    for p in story_script._flatten_predicates(path):
                        fld = p.get("field")
                        if fld:
                            val = (p.get("kind"), p.get("value"))
                            if fld in seen_fields:
                                self.assertEqual(seen_fields[fld], val, f"Contradictory guard on {ch.key} {seg['segment_id']}")
                            seen_fields[fld] = val

        # 3. Dynamic source sync: mutating catalog text propagates directly into rendered story pages
        mut_game = copy.deepcopy(self.game)
        ch00 = mut_game.chapters_by_key["CH00"]
        for loc, sentinel in (
            ("zh-Hans", "动态源码同步校验文本"),
            ("en", "Dynamic source sync sentinel line"),
            ("ja", "動的ソース同期テスト台詞"),
        ):
            mut_game.resolver.grado_catalogs[loc]["SCN-CH00-OMEN-FLAG"] = f"{sentinel}[A][X]"
            rendered = story_script.render_chapter_story(
                mut_game,
                ch00,
                0,
                loc,
                lang_switcher_fn=generate_wiki.lang_switcher,
                esc_md_fn=generate_wiki.esc_md,
            )
            self.assertIn(sentinel, rendered)

        # 4. Negative controls: missing story page, omitted segment, raw control tag, broken link, EN CJK leak, unmapped speaker
        mut_del = dict(self.pages)
        del mut_del["Restoration-of-Grado-JA-Ch05-Story.md"]
        errs = generate_wiki.validate_pages(mut_del, self.game)
        self.assertTrue(any("Ch05-Story" in e for e in errs), errs)

        mut_drop_seg = dict(self.pages)
        mut_drop_seg["Restoration-of-Grado-EN-Ch00-Story.md"] = mut_drop_seg[
            "Restoration-of-Grado-EN-Ch00-Story.md"
        ].replace("`SCN-CH00-OMEN-FLAG`", "`SCN-CH00-REMOVED`")
        errs = generate_wiki.validate_pages(mut_drop_seg, self.game)
        self.assertTrue(any("missing source segment SCN-CH00-OMEN-FLAG" in e for e in errs), errs)

        # Negative controls: deleting dialogue body, duplicating a segment, or swapping a speaker fails validation!
        orig_ch00_story = self.pages["Restoration-of-Grado-EN-Ch00-Story.md"]
        omen_seg = next(s for s in self.game.resolver.bindings["segments"] if s["segment_id"] == "SCN-CH00-OMEN-FLAG")
        omen_turns = story_script.parse_fe8_script(
            self.game.resolver.grado_catalogs["en"]["SCN-CH00-OMEN-FLAG"],
            "en",
            self.game.resolver.bindings["speakers"],
            omen_seg["speakers"],
            lambda spk_id: story_script.resolve_speaker_name(self.game, spk_id, "en"),
        )
        omen_text = generate_wiki.esc_md(omen_turns[0].paragraphs[0])
        mut_del_dialogue = dict(self.pages)
        mut_del_dialogue["Restoration-of-Grado-EN-Ch00-Story.md"] = orig_ch00_story.replace(omen_text, "", 1)
        self.assertNotEqual(mut_del_dialogue["Restoration-of-Grado-EN-Ch00-Story.md"], orig_ch00_story)
        errs = generate_wiki.validate_pages(mut_del_dialogue, self.game)
        self.assertTrue(any("missing narration text in SCN-CH00-OMEN-FLAG" in e for e in errs), errs)

        mut_dup_seg = dict(self.pages)
        mut_dup_seg["Restoration-of-Grado-EN-Ch00-Story.md"] += "\n### `SCN-CH00-OMEN-FLAG` · Scene\n\n> dup\n"
        errs = generate_wiki.validate_pages(mut_dup_seg, self.game)
        self.assertTrue(any("duplicate source segment SCN-CH00-OMEN-FLAG" in e for e in errs), errs)

        open_seg = next(s for s in self.game.resolver.bindings["segments"] if s["segment_id"] == "SCN-CH00-OPEN-01")
        open_turns = story_script.parse_fe8_script(
            self.game.resolver.grado_catalogs["en"]["SCN-CH00-OPEN-01"],
            "en",
            self.game.resolver.bindings["speakers"],
            open_seg["speakers"],
            lambda spk_id: story_script.resolve_speaker_name(self.game, spk_id, "en"),
        )
        duessel_turn = next(t for t in open_turns if t.speaker_name == "Duessel")
        duessel_line = f"**Duessel:** {generate_wiki.esc_md(duessel_turn.paragraphs[0])}"
        mut_wrong_spk = dict(self.pages)
        mut_wrong_spk["Restoration-of-Grado-EN-Ch00-Story.md"] = orig_ch00_story.replace(
            duessel_line, duessel_line.replace("**Duessel:**", "**Amelia:**", 1), 1
        )
        self.assertNotEqual(mut_wrong_spk["Restoration-of-Grado-EN-Ch00-Story.md"], orig_ch00_story)
        errs = generate_wiki.validate_pages(mut_wrong_spk, self.game)
        self.assertTrue(any("missing or misattributed dialogue in SCN-CH00-OPEN-01" in e for e in errs), errs)

        for bad_tok in ("[LoadFace][FID_Amelia]oops[NL][X]", "[ToggleSmile]", "[SendToBack]", "[FastPrint]", "[0x80]"):
            mut_raw_tag = dict(self.pages)
            mut_raw_tag["Restoration-of-Grado-EN-Ch01-Story.md"] += f"\n{bad_tok}\n"
            errs = generate_wiki.validate_pages(mut_raw_tag, self.game)
            self.assertTrue(any("leaked raw FE8 control tag" in e for e in errs), (bad_tok, errs))

        mut_no_backlink = dict(self.pages)
        mut_no_backlink["Restoration-of-Grado-EN-Ch01-Story.md"] = mut_no_backlink[
            "Restoration-of-Grado-EN-Ch01-Story.md"
        ].replace("](Restoration-of-Grado-EN-Ch01)", "](Restoration-of-Grado-EN)")
        errs = generate_wiki.validate_pages(mut_no_backlink, self.game)
        self.assertTrue(any("missing link back to walkthrough page Restoration-of-Grado-EN-Ch01" in e for e in errs), errs)

        mut_no_fwdlink = dict(self.pages)
        mut_no_fwdlink["Restoration-of-Grado-EN-Ch01.md"] = mut_no_fwdlink[
            "Restoration-of-Grado-EN-Ch01.md"
        ].replace("](Restoration-of-Grado-EN-Ch01-Story)", "](Restoration-of-Grado-EN)")
        errs = generate_wiki.validate_pages(mut_no_fwdlink, self.game)
        self.assertTrue(any("missing link to standalone story page Restoration-of-Grado-EN-Ch01-Story" in e for e in errs), errs)

        mut_en_cjk = dict(self.pages)
        mut_en_cjk["Restoration-of-Grado-EN-Ch00-Story.md"] += "\n剧情泄漏测试\n"
        errs = generate_wiki.validate_pages(mut_en_cjk, self.game)
        self.assertTrue(any("unexpected CJK text" in e for e in errs), errs)

        mut_unmapped_game = copy.deepcopy(self.game)
        mut_unmapped_game.resolver.bindings["speakers"]["NPC-UNMAPPED-TEST"] = {
            "fid_token": None,
            "portrait_id": None,
            "portrait_status": "test",
            "slot": None,
        }
        errs = generate_wiki.validate_pages(self.pages, mut_unmapped_game)
        self.assertTrue(any("Unmapped story speaker NPC-UNMAPPED-TEST" in e for e in errs), errs)

    def test_all_generated_wiki_pages_free_of_drifted_terminology(self) -> None:
        """TC-GRADO-TEXT-CONSISTENCY-001: all 178 generated wiki pages stay aligned with adapter.py terminology (#623)."""
        adapter_spec = importlib.util.spec_from_file_location(
            "grado_text_adapter_wiki",
            REPO_ROOT / "examples/restoration-of-grado/text/adapter.py",
        )
        assert adapter_spec is not None and adapter_spec.loader is not None
        adapter_mod = importlib.util.module_from_spec(adapter_spec)
        adapter_spec.loader.exec_module(adapter_mod)

        zh_rules = list(adapter_mod._FORBIDDEN_TERMINOLOGY_DRIFT["zh-Hans"])
        ja_rules = list(adapter_mod._FORBIDDEN_TERMINOLOGY_DRIFT["ja"])
        findings: list[str] = []
        for page_name, content in sorted(self.pages.items()):
            if "-ZH" in page_name or page_name in ("Home.md", "_Sidebar.md"):
                for drifted, canonical in zh_rules:
                    if drifted in content:
                        findings.append(f"{page_name}: {drifted!r} -> {canonical}")
            if "-JA" in page_name:
                for drifted, canonical in ja_rules:
                    if drifted in content:
                        findings.append(f"{page_name}: {drifted!r} -> {canonical}")
        self.assertEqual(findings, [], f"drifted terminology found in generated wiki pages: {findings}")

    def test_tc_grado_enemy_ai_range_001_trilingual_wiki_ai_labels(self) -> None:
        """TC-GRADO-ENEMY-AI-RANGE-001 (#724): Wiki fmt_ai and rendered walkthroughs distinguish
        Range Guard {AI_A_00, AI_B_03} from Stationary {AI_A_03, AI_B_03} across zh-Hans/en/ja."""
        expected = {
            "zh-Hans": ("主动进攻", "范围迎击", "原地待机（不移动）"),
            "en": ("Aggressive", "Attack in Range", "Stationary (No Move)"),
            "ja": ("積極攻撃", "範囲内迎撃", "その場待機（移動しない）"),
        }
        for locale, (agg, rng, stat) in expected.items():
            self.assertEqual(generate_wiki.fmt_ai(["AI_A_00", "AI_B_00", "0", "0"], locale), agg)
            self.assertEqual(generate_wiki.fmt_ai(["AI_A_00", "AI_B_03", "0", "0"], locale), rng)
            self.assertEqual(generate_wiki.fmt_ai(["AI_A_03", "AI_B_03", "0", "0"], locale), stat)
            self.assertEqual(generate_wiki.fmt_ai(["AI_A_00", "AI_B_03", "0", "0x20"], locale), stat)
            self.assertNotEqual(
                generate_wiki.fmt_ai(["AI_A_03", "AI_B_03", "0", "0"], locale),
                rng,
                f"Negative control: AI_A_03/AI_B_03 must not be mislabeled as {rng!r} in {locale}",
            )
            slug = {"zh-Hans": "ZH", "en": "EN", "ja": "JA"}[locale]
            ch00_md = self.pages[f"Restoration-of-Grado-{slug}-Ch00.md"]
            ch04_md = self.pages[f"Restoration-of-Grado-{slug}-Ch04.md"]
            ch14_md = self.pages[f"Restoration-of-Grado-{slug}-Ch14.md"]
            self.assertIn(rng, ch00_md)
            self.assertIn(stat, ch00_md)
            self.assertIn(stat, ch04_md)
            self.assertNotIn(rng, ch04_md)
            self.assertIn(rng, ch14_md)
            self.assertIn(stat, ch14_md)


if __name__ == "__main__":
    unittest.main()
