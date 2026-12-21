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

- **Simplified Chinese (`zh-Hans`)**: `Restoration-of-Grado-ZH` (34 pages)
- **English (`en`)**: `Restoration-of-Grado-EN` (34 pages)
- **Japanese (`ja`)**: `Restoration-of-Grado-JA` (34 pages)
- Plus root navigation `Home.md` and `_Sidebar.md` (preserving all framework
  portal links) — **104 wiki pages total**.

## Authoritative data sources

Every stat, growth rate, expected Lv.20 average, class cap, promotion bonus,
weapon/item entry, shop price, chest/village coordinate, recruitment rule,
support chain, choice label, national ending preview, and chapter terrain map
is extracted directly from the repository's live sources:

- `examples/restoration-of-grado/data/` (`characters.json`, `supports.json`,
  `support_policy.json`, `build_grado_supports.py`)
- `examples/restoration-of-grado/providers/chapterdata.c` and `src/ch*_events.c`
- `examples/restoration-of-grado/text/` (`bindings.json`, `catalog.{en,ja,zh-Hans}.json`,
  `release_texts.txt`, `release_mapping.json`, `release_authored_{ja,zh_hans}.json`)
- `src/data/` (`classes.json`, `items.json`, `weapontriangle.json`,
  `terrainstats.json`, `movecost.json`), `src/classchg-data.c`,
  `src/bmreliance-data.c`, `src/data_itembonus.c`
- `graphics/map/layout/grado/CH*.mar`, `examples/restoration-of-grado/assets/maps/CH02.tmx`,
  and `graphics/map/TileConfiguration{1,2,3,4,5,6,8}.S`

No copyrighted game bitmap/sprite assets are exported; chapter maps render as
clean monospace terrain diagrams decoded directly from tile configurations.

## Usage

```bash
# Validate all 104 trilingual wiki pages in memory
python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate

# Regenerate into a local clone of fireemblem8-expansion.wiki.git
python3 examples/restoration-of-grado/wiki/generate_wiki.py \
    --out-dir /path/to/fireemblem8-expansion.wiki \
    --validate
```

## TC-GRADO-WIKI-001

**Scope:** Deterministic generation, link closure, trilingual parity, and
source-data accuracy of the 3-language (`zh-Hans`, `en`, `ja`) Restoration of
Grado player wiki.

**Dependencies / conflicts:** None (`none`). Read-only over existing
`examples/restoration-of-grado/`, `src/data/`, `texts/`, and `graphics/map/`
sources; zero ROM, RAM, save, configuration, or archival-lane impact.

**Prerequisites:** Repository root checkout and Python 3. No built ROM,
emulator, save file, or network access is required.

**Procedure:**

1. Run `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_*.py' -v`.
2. Run `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.
3. Confirm all 104 pages emit deterministically (`Home.md`, `_Sidebar.md`, and
   34 symmetric pages per locale: portal, 22 chapter walkthroughs, and 11
   detailed game-data/story/play guides).
4. Confirm positive parity against live game tables (26 playable characters,
   22 chapters with exact map dimensions, 7 shops, 44 support pairs, 10
   strategic choices, both Gaiden unlocks, and all 4 parallel national endings)
   and negative controls failing loudly on broken links, missing locale pages,
   placeholder tokens, and cross-locale CJK leakage on English pages.

**Expected result:** Every unit test and `--validate` exits `0` with zero
errors; negative controls detect injected defects deterministically.
