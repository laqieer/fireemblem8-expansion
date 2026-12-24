# Map quality linter and auto-fixer test procedures

Tester-facing verification procedures for the declarative rule-driven map
quality linter and auto-fixer (`scripts/assets/map_lint.py` and
`scripts/assets/fe8_map_rules.json`), tracked in
[`registry.json`](registry.json).

## `TC-ASSETS-MAP-LINT-001`: Audit and auto-repair map edge, halo, and shadow defects via declarative rules

- **Feature:** `map-quality-lint` ([`../map_quality_lint.md`](../map_quality_lint.md))
- **Originating issue:** [#617](https://github.com/laqieer/fireemblem8-expansion/issues/617)
- **Supported configuration or artifact:** Host Python CLI (`python3 -m scripts.assets.map_lint`) against `.mar` and `tmx-safe-v1` `.tmx` chapter maps across supported source profiles (`FE8_PROJECT=default` and `FE8_PROJECT=restoration-of-grado`).
- **Prerequisites and clean starting state:** Clean repository checkout with Python 3 and Pillow (`PIL.Image`); no pre-generated `.4bpp` or `.gbapal` build outputs required.

### Actions

1. Run `python3 -B -m unittest scripts.assets.tests.test_map_lint -v`.
2. Run `python3 -m scripts.assets.map_lint graphics/map/layout/grado/CH06.mar --mode check`, `python3 -m scripts.assets.map_lint examples/restoration-of-grado/assets/maps/CH02.tmx --mode check`, and `python3 -m scripts.assets.map_lint --grado-all --mode check`.
3. Copy `graphics/map/layout/grado/CH06.mar` (`19x12`, `TC2`) to a temporary `.mar` file and inject a chopped `TC2` grass-to-stone fringe (`516` adjacent to `128`) and an unbacked `422` road shadow; run `python3 -m scripts.assets.map_lint <temp-tc2.mar> --width 19 --height 12 --tileset 2 --dry-run` and verify `<temp-tc2.mar>` is unchanged, then run `python3 -m scripts.assets.map_lint <temp-tc2.mar> --width 19 --height 12 --tileset 2 --autofix --output <repaired-tc2.mar>` and `python3 -m scripts.assets.map_lint <repaired-tc2.mar> --width 19 --height 12 --tileset 2 --check`. Repeat on a temporary copy of `graphics/map/layout/grado/CH11.mar` (`20x13`, `TC1`) with an unclosed `70` meadow clearing and `742 -> 745` foothill seam using `--width 20 --height 13 --tileset 1`.
4. Run `python3 scripts/check_docs.py --check` and `python3 scripts/artifact_guard.py --index`.

### Expected result

- `check` mode reports `0` errors on clean `.mar` and `.tmx` maps (exit `0`), reports exact `(x, y)`, `metatile`, `terrain`, `rule_id`, `severity`, and non-empty `suggested_replacements` on defective maps (exit `1` when any `error` rule triggers, exit `0` when only `warning` rules trigger unless `--fail-on-warning` is passed), and opens zero gitignored build artifacts.
- Custom `--rules <path.json>` configurations honor per-rule `severity` (`"error"` vs `"warning"`), `enabled` (`true` / `false`), and `autofix` (`true` / `false`) settings, and malformed rulesets fail closed with exit code `2`.
- `dry-run` mode prints the deterministic `[FIX]` plan without mutating disk files.
- `autofix` mode writes valid `.mar` and `tmx-safe-v1` `.tmx` maps that preserve terrain on terrain-preserving rules and subsequently pass `--mode check` with `0` errors.

### Negative control

Injecting chopped `TC2` road fringes, unbacked directional shadows (`422` / `824`), unclosed `TC1` clearings (`70`), grass-tuft `TC5` stone-hall shadows (`762`), `TERRAIN_WALL_DAMAGED` with `"severity": "error"` or `--fail-on-warning`, high-ID plains seams (`742 -> 745`), or malformed rule JSON causes `map_lint.py` to fail closed with non-zero exit codes (`1` for rule errors, `2` for invalid rulesets/inputs), and disabling `"autofix": false` leaves violations unmutated.

### Interactions and save compatibility

Host-only authoring and validation CLI. Dependencies and conflicts: `none`.
Zero ROM, EWRAM, IWRAM, save-format (`EXPANSION_SAVE_COMPAT_EPOCH`), localization,
or archival-lane (`make legacy`) impact.

### Automation

- `python3 -B -m unittest scripts.assets.tests.test_map_lint -v` exercises all
  rule kinds, severity/enable/autofix overrides, `.mar` and `.tmx` round-trips,
  `check`/`dry-run`/`autofix`/`--json` CLI modes, and clean-checkout file-access
  guards.

### Cleanup and limitations

Temporary test directories are removed automatically on test exit. Multi-tile
landmark layout design (`3x3` villages or custom room topology) remains an
authoring choice when no single-cell terrain-preserving replacement exists.
