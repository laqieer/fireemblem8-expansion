"""Pure-stdlib shared GitHub Wiki slug catalog for Restoration of Grado.

Imported by both ``examples/restoration-of-grado/wiki/generate_wiki.py`` and
``scripts/docs_i18n.py`` so documentation governance stays 100% stdlib-only
(no Pillow/NumPy requirement) while validating every internal Wiki link against
the exact generated Grado page slug set.
"""

from __future__ import annotations

GRADO_LOCALES: tuple[str, ...] = ("zh-Hans", "en", "ja")

GRADO_LOCALE_SLUG: dict[str, str] = {
    "zh-Hans": "ZH",
    "en": "EN",
    "ja": "JA",
}

GRADO_CHAPTER_SLUGS: tuple[str, ...] = (
    "Ch00",
    "Ch01",
    "Ch02",
    "Ch03",
    "Ch04",
    "Ch05",
    "Ch05x",
    "Ch06",
    "Ch07",
    "Ch08",
    "Ch09",
    "Ch10",
    "Ch11",
    "Ch12",
    "Ch13",
    "Ch14",
    "Ch15",
    "Ch16",
    "Ch17",
    "Ch18",
    "Ch18x",
    "ChFinal",
)

GRADO_DATA_PAGES: tuple[tuple[str, str], ...] = (
    ("Differences",            "page_differences"),
    ("Characters-Recruitment", "page_recruit"),
    ("Characters-Stats",       "page_stats"),
    ("Characters-Growths",     "page_growths"),
    ("Classes",                "page_classes"),
    ("Items",                  "page_items"),
    ("Shops-Chests",           "page_shops"),
    ("Supports",               "page_supports"),
    ("Mechanics",              "page_mechanics"),
    ("Choices-Endings",        "page_choices"),
    ("Bosses",                 "page_bosses"),
    ("Play-Guide",             "page_play"),
)


def grado_page_name(locale: str, suffix: str = "") -> str:
    base = f"Restoration-of-Grado-{GRADO_LOCALE_SLUG[locale]}"
    return f"{base}-{suffix}" if suffix else base


def grado_story_slug(ch_slug: str) -> str:
    return f"{ch_slug}-Story"


def all_grado_wiki_slugs() -> frozenset[str]:
    """Return all 171 deterministic Restoration of Grado Wiki page slugs."""
    slugs: set[str] = set()
    for locale in GRADO_LOCALES:
        slugs.add(grado_page_name(locale))
        for ch_slug in GRADO_CHAPTER_SLUGS:
            slugs.add(grado_page_name(locale, ch_slug))
            slugs.add(grado_page_name(locale, grado_story_slug(ch_slug)))
        for data_slug, _ui_key in GRADO_DATA_PAGES:
            slugs.add(grado_page_name(locale, data_slug))
    return frozenset(slugs)
