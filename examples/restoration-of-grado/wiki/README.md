# Restoration of Grado — Trilingual Player Wiki Generator

This directory contains the deterministic Python generator and validator for
the **Restoration of Grado** player-facing GitHub Wiki
([`https://github.com/laqieer/fireemblem8-expansion/wiki`](https://github.com/laqieer/fireemblem8-expansion/wiki)),
modeled after classic Fire Emblem walkthrough and game-data portals
(`fireemblem.net/fe/fe8/index.htm`).

## Supported languages

Because **Restoration of Grado** ships natively in **3 languages**
(`zh-Hans`, `en`, `ja`), the generator emits a complete, symmetric 3-language
wiki with a direct language-switcher bar on every page:

- **Simplified Chinese (`zh-Hans`)**: `Restoration-of-Grado-ZH` (57 pages)
- **English (`en`)**: `Restoration-of-Grado-EN` (57 pages)
- **Japanese (`ja`)**: `Restoration-of-Grado-JA` (57 pages)
- Plus trilingual root framework navigation `Home.md`, `Home-JA.md`,
  `Home-ZH.md`, trilingual project showcase pages
  `Projects-Built-on-FE8-Expansion.md`, `Projects-Built-on-FE8-Expansion-JA.md`,
  `Projects-Built-on-FE8-Expansion-ZH.md`, and `_Sidebar.md` (rendered from the
  repository's single source `docs/i18n/wiki_portal.json` +
  `docs/i18n/manifest.json` via `scripts/docs_i18n.py`) — **178 Markdown pages + 22 rendered Live Game Map PNGs
  (`images/maps/CH00.png`..`CHFINAL.png`) + 26 playable character portrait PNGs
  (`images/portraits/<slug>.png`) + 8 animated 96×80 full-face GIFs for the new
  original Grado characters (`images/portraits/<slug>_full.gif`, eye blink &
  3-frame talking mouth animation)**.

## Authoritative data sources

Every stat, growth rate, expected Lv.20 average, class cap, promotion bonus,
weapon/item entry, shop price, chest/village coordinate, recruitment rule,
support chain, choice label, national ending preview, vanilla-vs-Grado diff,
and both Live Game Map PNGs (annotated with numbered unit badges `P#`/`N#`/`E#`/`R#`
and indexed area-event rectangles `A`, `B`, ...) and ASCII Tactical Terrain Maps
are extracted directly from the repository's live sources:

- `examples/restoration-of-grado/data/` (`characters.json`, `supports.json`,
  `support_policy.json`, `build_grado_supports.py`)
- `examples/restoration-of-grado/providers/chapterdata.c` and `src/ch*_events.c`
- `examples/restoration-of-grado/text/` (`bindings.json`, `catalog.{en,ja,zh-Hans}.json`,
  `release_texts.txt`, `release_mapping.json`, `release_authored_{ja,zh_hans}.json`)
- `src/data/` (`characters.json`, `classes.json`, `items.json`, `weapontriangle.json`,
  `terrainstats.json`, `movecost.json`, `data_8B363C.c`), `src/events_udefs.c`,
  `src/events/ch1-eventudefs.h`, `src/classchg-data.c`,
  `src/bmreliance-data.c`, `src/data_itembonus.c`
- `graphics/map/layout/grado/CH*.mar`, `examples/restoration-of-grado/assets/maps/CH02.tmx`,
  `graphics/map/ObjectType*.png`, `graphics/map/TileAnimations*_frame_0.png`,
  `graphics/map/MapPalette*.pal`, `graphics/map/LagdouRuins8Palette.pal`,
  and `graphics/map/TileConfiguration{1,2,3,4,5,6,8}.S`
- `examples/restoration-of-grado/assets/manifest.json`, `assets/portrait_registry.json`,
  `graphics/portraits/grado/<name>/`, `graphics/portrait/`,
  `graphics/misc/gBattleForecast_{0,1}.tsa.bin`, `src/face.c`, and `include/constants/faces.h`

Rendered map PNGs, portrait PNGs, and animated full-face GIFs are emitted only
into `--out-dir/images/{maps,portraits}/` when publishing to the external wiki
repository and are never committed to the main source tree.

## Usage

```bash
# Validate all 178 trilingual wiki pages in memory
python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate

# Regenerate all 178 Markdown pages + 22 annotated Live Game Map PNGs
python3 examples/restoration-of-grado/wiki/generate_wiki.py \
    --out-dir /path/to/fireemblem8-expansion.wiki \
    --validate
```

## TC-GRADO-WIKI-001

**Scope:** Deterministic generation, link/fragment/image closure, trilingual
parity, annotated GBA Live Game Map rendering, per-phase reinforcement unit
tables, vanilla-vs-Grado difference documentation, and source-data accuracy of
the 3-language (`zh-Hans`, `en`, `ja`) Restoration of Grado player wiki.

**Dependencies / conflicts:** None (`none`). Read-only over existing
`examples/restoration-of-grado/`, `src/data/`, `texts/`, and `graphics/map/`
sources; zero ROM, RAM, save, configuration, or archival-lane impact.

**Prerequisites:** Repository root checkout, Python 3, Pillow (`PIL`), and NumPy.
No built ROM, emulator, save file, or network access is required.

**Procedure:**

1. Run `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_*.py' -v`.
2. Run `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
3. Confirm all 178 Markdown pages emit deterministically (`Home.md`,
   `Home-JA.md`, `Home-ZH.md`, `Projects-Built-on-FE8-Expansion.md`,
   `Projects-Built-on-FE8-Expansion-JA.md`,
   `Projects-Built-on-FE8-Expansion-ZH.md`, `_Sidebar.md`, and 57 symmetric
   pages per locale: portal, 22 chapter walkthroughs, 22 separate chapter
   story & dialogue pages, and 12 detailed game-data/differences/story/play
   guides) plus
   all 22 annotated Live Game Map PNGs (`images/maps/CH00.png`..`CHFINAL.png`),
   all 26 playable character 80×72 RGBA portrait PNGs
   (`images/portraits/<slug>.png`), and all 8 animated 96×80 full-face GIFs
   (`images/portraits/<slug>_full.gif` for `odo`, `reva`, `rein`, `elna`,
   `falk`, `perrin`, `vera`, `halric` with eye-blink and 3-frame talking mouth
   animation).
4. Confirm positive parity against live game tables (26 playable characters
   with embedded portraits on Character Recruitment & Profiles, vanilla-vs-Grado
   diffs, 22 chapters with Live Game Map preceding Tactical Terrain Map,
   indexed `P#`/`N#`/`E#`/`R#` unit tables and `A..` area-event tables,
   pixel-level GBA 4bpp/palette/flip/animated-tile map decoding, pixel-level
   FE8 `PutFace80x72` / formatted-sheet portrait decoding, exact overlay/badge
   coordinates, per-phase reinforcement tables, 8 shops, 44 support pairs, 10
   strategic choices, both Gaiden unlocks, and all 4 parallel national endings)
   and negative controls failing loudly on broken links/fragments/images,
   missing portrait links, blank/swapped tilesets or dropped map overlays,
   wrong portrait Standard/Raised TSA assembly, missing locale pages,
   placeholder tokens, and cross-locale CJK leakage on English pages.

**Expected result:** Every unit test and `--validate` exits `0` with zero
errors; negative controls detect injected defects deterministically.

## TC-GRADO-WIKI-CAPS-001

**Scope:** [#645](https://github.com/laqieer/fireemblem8-expansion/issues/645).
Expected Average Stats use green inline math for all seven stats at the final
class cap, including HP and the universal Luck cap of 30. Uncapped values stay
plain, even when their displayed one-decimal value rounds to the cap.
Calculations and growth-rate tables are unchanged across all three languages.

**Dependencies / conflicts:** Existing class data and generator; no known
conflicts. No ROM, RAM, save, configuration, or archival-lane changes.

**Prerequisites / cleanup:** Same Python dependencies as TC-GRADO-WIKI-001;
no ROM or save required. Generate into a temporary directory and remove only
that directory after inspection.

**Procedure:**

1. Run `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_generate_wiki.py' -k expected_stats -v`.
2. Run the generator with `--out-dir /path/to/temporary/wiki --skip-maps --skip-portraits --validate`.
3. Inspect Expected Average Stats on each `Restoration-of-Grado-{EN,JA,ZH}-Characters-Growths.md`
   page: capped values are green, uncapped values are plain, and all numeric
   values retain one decimal. Check prepromoted/dancer, normal promotion,
   unpromotable, and both steps of trainee routes against the final class caps.

**Automation / negative control:** The focused tests exercise every rendering
route in all locales and verify numeric parity against uncolored output.
Boundary inputs cover every stat, zero caps, Luck, and below-cap rounding.
The pre-change generator renders capped cells plain and fails the route test.
GitHub renders the emitted `$\color{green}{value}$` math; HTML styles are not used.

## TC-GRADO-WIKI-STORY-001

**Scope:** [#713](https://github.com/laqieer/fireemblem8-expansion/issues/713).
Generate 66 separate per-chapter Story & Dialogue Wiki pages
(`Restoration-of-Grado-{ZH,EN,JA}-{Ch00..ChFinal}-Story.md`) directly from
`examples/restoration-of-grado/text/bindings.json`, `catalog.{zh-Hans,en,ja}.json`,
and the live chapter C event scripts, strictly separated from the 22 chapter
walkthrough pages and reciprocally linked from the portal, walkthroughs, and
trilingual language switchers.

**Dependencies / conflicts:** Existing wiki generator and Restoration of Grado
text bindings/catalogs; conflicts: `none`. Host-only documentation generation
tooling with zero ROM, RAM, save, configuration, or archival-lane impact.

**Prerequisites / cleanup:** Same Python dependencies as `TC-GRADO-WIKI-001`;
no ROM or save required. Generate into a temporary directory and remove only
that directory after inspection.

**Procedure:**

1. Run `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_generate_wiki.py' -k story -v`.
2. Run `python3 examples/restoration-of-grado/wiki/generate_wiki.py --out-dir /path/to/temporary/wiki --skip-maps --skip-portraits --validate`.
3. Inspect generated `Restoration-of-Grado-{ZH,EN,JA}-{Ch00..ChFinal}-Story.md`
   pages: verify each chapter's story script lives on its own `-Story` page
   (separate from `{ChSlug}.md`), links reciprocally with its walkthrough,
   portal, previous/next chapter story pages, and the other two languages,
   renders chronologically ordered speaker-attributed dialogue and narration
   blocks with source `segment_id`s and localized branch conditions, covers
   100% of chapter narrative/choice/notice/ending segments (including all 4
   parallel national endings and solo/paired epilogues on `ChFinal-Story`),
   and leaks zero raw FE8 control tags or cross-locale CJK text on EN pages.

**Automation / negative control:** Focused unit tests and `--validate` assert
100% segment coverage, speaker resolution across all `bindings.json` speakers,
FE8 slot/face/pause/paragraph parsing, chronological ordering, CommonMark bold
formatting, and live catalog mutation propagation. Negative controls verify
that dropping a `-Story` page, omitting a `segment_id`, injecting raw FE8
control tags (`[LoadFace]`, `[NL]`, `[X]`), breaking walkthrough↔story links,
injecting CJK onto an EN story page, or leaving a speaker unmapped each fail
validation deterministically; the pre-change generator emits only 112 pages
without any `-Story` pages.
