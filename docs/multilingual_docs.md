# Multilingual documentation and Wiki synchronization

🌐 **English** | [日本語](ja/multilingual_docs.md) | [简体中文](zh-Hans/multilingual_docs.md)

This document defines the repository's **English (`en`)**, **Japanese (`ja`)**,
and **Simplified Chinese (`zh-Hans`)** synchronization contract for
`README.md`, core framework guides under `docs/`, and the
[project wiki](https://github.com/laqieer/fireemblem8-expansion/wiki)
(issue #627). Its purpose is to eliminate cross-language content conflicts
deterministically in CI without committing per-file content-hash ledgers.

## Single source and registered mirrors

- **Multilingual document manifest:** `docs/i18n/manifest.json` declares the
  canonical `en` file and its synchronized `ja` and `zh-Hans` counterparts for
  every trilingual document set (`README.md`, `docs/README.md`, and the core
  onboarding/governance guides). Every file under `docs/ja/`, `docs/zh-Hans/`,
  or root `README.<locale>.md` must be registered here; orphan translations
  fail CI immediately.
- **Trilingual Wiki framework portal:** `docs/i18n/wiki_portal.json` is the
  single source of truth for the framework Wiki pages (`Home.md`,
  `Home-JA.md`, `Home-ZH.md`, `Projects-Built-on-FE8-Expansion.md`,
  `Projects-Built-on-FE8-Expansion-JA.md`,
  `Projects-Built-on-FE8-Expansion-ZH.md`, and `_Sidebar.md`). Both
  `scripts/docs_i18n.py` and
  `examples/restoration-of-grado/wiki/generate_wiki.py` render those pages
  from this same specification, ensuring all 112 generated Wiki pages stay
  aligned with live repository documentation.
- **No hash ledger:** sync verification is computed directly from the live
  working tree and Git diffs rather than a committed SHA-256 ledger.

## Automated anti-conflict invariants

`scripts/check_docs.py --check` invokes `scripts/docs_i18n.py` automatically
on every Build CI run and fails closed if any of these invariants break:

| Check | What it enforces | Prevents |
| --- | --- | --- |
| Manifest & orphan coverage | Exact `en`/`ja`/`zh-Hans` registration, mandatory `README.md` + `docs/README.md`, zero unregistered files under `docs/ja/` or `docs/zh-Hans/` | Missing translations or unmonitored fork copies |
| Reciprocal language switcher | Standardized top `🌐` bar linking all three locales with the current locale bolded | Broken or asymmetric language navigation |
| Heading hierarchy parity | Identical ATX heading-level sequence across `en`, `ja`, and `zh-Hans` | Added, removed, reordered, or re-leveled sections in one locale only |
| Fenced code block parity | Verbatim language tags and code/command lines in every section | Drifted build commands, CLI flags, or example outputs |
| Inline technical token parity | Matching canonicalized backtick code-span multisets per section | Stale Make targets, C symbols, file paths, or configuration names |
| Table geometry parity | Matching column count and data row count for every Markdown table per section | Missing or extra rows in support matrices, API indexes, or doc lists |
| Link & URL parity | Matching canonical internal links and external URLs per section, plus locale-preferred internal linking (`ja` → `docs/ja/...`, `zh-Hans` → `docs/zh-Hans/...`, localized Wiki Home links) | Broken cross-references or accidental jumps back to English |
| Issue / case ID parity | Matching `#NNN` and `TC-...` reference multisets per section | Unsynchronized issue or tester-case citations |
| Locale hygiene | Kana required in `ja`, Han required and no stray kana in `zh-Hans`, no stray CJK in `en`, no `TODO`/`TBD`/`FIXME` placeholders | Untranslated copy-pastes or mixed-script leakage |
| Wiki portal live-path check | Every `blob/master/...` link, `raw/master/...` asset, and `make TARGET` in rendered `Home.md`/`Home-JA.md`/`Home-ZH.md`/`_Sidebar.md` resolves against the real repo | Stale Wiki links, missing preview assets, or missing localized portal routes |

## Contributor workflow and commands

Whenever you modify a canonical English document listed in
`docs/i18n/manifest.json`, update its `ja` and `zh-Hans` counterparts in the
same commit and run:

```bash
python3 scripts/docs_i18n.py --check --check-diff origin/master
python3 scripts/check_docs.py --check --check-examples
```

- `--check` validates all structural, technical-fact, hygiene, and Wiki portal
  invariants across the repository.
- `--check-diff <base>` inspects `git diff --name-only <base>...HEAD` and
  fails if a canonical `en` document changed without updating both `ja` and
  `zh-Hans` (catching pure-prose edits as well as structural edits).
- `--status` prints all registered trilingual document sets.

To regenerate or verify a local checkout of the separate
`fireemblem8-expansion.wiki.git` repository:

```bash
python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate
python3 scripts/docs_i18n.py --check-wiki /path/to/fireemblem8-expansion.wiki
```

## Extending coverage to another document

1. Translate the canonical English document into `docs/ja/<name>.md` and
   `docs/zh-Hans/<name>.md`, keeping the exact section outline, code blocks,
   inline technical tokens, tables, links, and issue/case references.
2. Add reciprocal `🌐` language switcher bars to all three files and update
   links from already-translated docs to point to the new localized mirrors.
3. Register the new document set in `docs/i18n/manifest.json` and add the two
   new files to `docs/documentation-inventory.md`.
4. Run `python3 scripts/check_docs.py --check --check-examples` and
   `python3 -m unittest discover -s scripts/docs_check_tests -v`.

## Dependencies, conflicts, and tester case

- **Dependencies:** `scripts/check_docs.py`,
  `examples/restoration-of-grado/wiki/generate_wiki.py`.
- **Conflicts / ROM / RAM / save impact:** None (`none`). This is host-only
  documentation governance tooling with zero target-ROM or archival-lane
  impact.
- **Tester-facing procedure:** [`TC-DOCS-I18N-001`](test-cases/foundation.md#tc-docs-i18n-001-multilingual-readme-docs-and-wiki-sync-enforces-trilingual-parity).
