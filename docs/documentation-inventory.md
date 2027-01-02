# Documentation inventory

This is the machine-checked, exact-coverage registry of **every** file
with a recognized Markdown extension, tracked (or untracked-but-not-
ignored, in a dev worktree) in this repository (see
[`docs/README.md`](README.md) for the human-oriented narrative
index/learning-paths view of the same set). The recognized extension set
is small, explicit, and documented: `.md`, `.markdown`, `.mdown`, `.mkd`, `.mkdn`
(matched case-insensitively -- see
[`scripts/check_docs.py`](../scripts/check_docs.py)'s
`RECOGNIZED_MARKDOWN_EXTENSIONS`); an unrecognized extension (`.txt`,
`.mdx`, ...) is never swept in just because it looks Markdown-adjacent.
`scripts/check_docs.py` parses the delimited block below and fails closed
if:

- any Git-tracked or untracked-but-not-ignored file whose extension is one
  of the recognized Markdown extensions above (discovered from the full
  `git ls-files --cached --others --exclude-standard` listing filtered by
  extension in Python -- not a `*.md`-only pathspec glob, which would
  silently miss any other recognized extension) is missing an entry here,
  or
- any entry here references a recognized-Markdown-extension path that
  doesn't exist/isn't tracked, or
- any entry has an empty owner/scope, or a `status` outside the controlled
  enum below.

Each line is `- path | owner | status | scope` (exactly four
`|`-delimited fields). This is a deliberately small, bespoke,
line-oriented format -- not YAML/JSON and not parsed by any third-party
Markdown library, so it stays stdlib-parseable and diff-friendly.

## Status enum

| Status | Meaning |
| --- | --- |
| `current` | Authoritative, actively maintained, expected to reflect `master`. |
| `historical` | Archival / point-in-time; not re-verified against `master`. |
| `generated` | Machine-generated report/inventory -- never hand-edit its content (only this registry's metadata *about* it). |
| `subsystem-reference` | Deep reference scoped to one subsystem/tool, not part of the top-level learning path. |
| `deprecated` | Superseded; kept only for compatibility/history. |
| `evidence` | Issue/closure *candidate* evidence report -- explicitly not a closure claim. |
| `template` | Intentionally unfilled scaffolding. |

## Entries

<!-- DOCS-INVENTORY:BEGIN -->
- examples/restoration-of-grado/assets/README.md | laqieer | current | Optional Grado native visual source inputs, format controls and TC-GRADO-NATIVE-VISUALS-001; not game qualification
- examples/restoration-of-grado/fonts/README.md | laqieer | current | Optional Grado full-corpus FEHRR-first + FEBuilderGBA fallback CJK font assets and TC-GRADO-CJK-FONTS-001; not game qualification
- examples/restoration-of-grado/m0b/README.md | laqieer | current | Restoration of Grado M0B four-profile, CJK glyph, resource-budget, and save-compat qualification and TC-GRADO-M0B-001
- examples/restoration-of-grado/m1/README.md | laqieer | current | Restoration of Grado M1 vertical slice (CH-00 Prologue + CH-02 Opening Politics & Choice) and TC-GRADO-M1-001
- examples/restoration-of-grado/m2/README.md | laqieer | current | Restoration of Grado M2 early campaign (CH-01 / CH-03 / CH-04, 4-axis retirement, and soft-lock safety) and TC-GRADO-M2-001
- examples/restoration-of-grado/m3/README.md | laqieer | current | Restoration of Grado M3 mid-campaign (CH-05 / CH-05X / CH-06 / CH-07 / CH-08, Renais & Saltroad choices) and TC-GRADO-M3-001
- examples/restoration-of-grado/m4/README.md | laqieer | current | Restoration of Grado M4 crisis arc (CH-09 / CH-10 / CH-11 / CH-12, medical network, truth & ration choices, false Lyon) and TC-GRADO-M4-001
- examples/restoration-of-grado/m5/README.md | laqieer | current | Restoration of Grado M5 late campaign (CH-13 / CH-14 / CH-15 / CH-16, Wyvern/Village/dual Rausten choices, aftershock evacuation) and TC-GRADO-M5-001
- examples/restoration-of-grado/m6/README.md | laqieer | current | Restoration of Grado M6 final campaign (CH-17 / CH-18 / CH-18X / CH-FINAL, 4 parallel endings, BOSS-DREAM seal) and TC-GRADO-M6-001
- examples/restoration-of-grado/m7/README.md | laqieer | current | Restoration of Grado M7 supports (44 reciprocal C/B/A pairs, 132 conversations), paired-ending overlays, and TC-GRADO-M7-001
- examples/restoration-of-grado/m8/README.md | laqieer | current | Restoration of Grado M8 native endings (4 national + 14 overlay domains, 26 solo, 44 paired), 78,732 state-space qualification, and TC-GRADO-M8-001
- examples/restoration-of-grado/m9/README.md | laqieer | current | Restoration of Grado M9 economy, 8 progress anchors, 3-difficulty monotonicity, no-grind progression, shops, promotions, and TC-GRADO-M9-001
- examples/restoration-of-grado/m10/README.md | laqieer | current | Restoration of Grado M10 complete 22-chapter playable Alpha qualification, cross-chapter defect fixes, measured budgets, Beta/RC/Release boundary, and TC-GRADO-M10-001
- examples/restoration-of-grado/text/README.md | laqieer | current | Optional Grado typed narrative bindings, CH00/CH02 trilingual catalogs, FE8 text adapter, and TC-GRADO-NARRATIVE-001
- examples/restoration-of-grado/wiki/README.md | laqieer | current | Deterministic trilingual (zh-Hans, en, ja) Restoration of Grado player wiki generator, validator, and TC-GRADO-WIKI-001
- examples/restoration-of-grado/README.md | laqieer | current | Optional native allocation and guide ownership; TC-GRADO-ALLOCATION-001/TC-GRADO-GUIDE-001, not a qualified game/save implementation
- docs/text_generation.md | laqieer | current | Shared text CLI, atomic per-file publication, and TC-TEXT-ATOMIC-PUBLICATION-001
- README.md | laqieer | current | Top-level project overview, quick start, and doc-index pointer
- README.ja.md | laqieer | current | Synchronized Japanese (ja) top-level README mirror governed by docs/i18n/manifest.json (issue #627)
- README.zh-Hans.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) top-level README mirror governed by docs/i18n/manifest.json (issue #627)
- CONTRIBUTING.md | laqieer | current | Contribution workflow: prep, fast checks, full gates, PR provenance
- .github/copilot-instructions.md | laqieer | current | GitHub Copilot agent guidance for this repository
- .github/skills/development-workflow/SKILL.md | laqieer | current | Project-scoped Copilot skill for feature and bug triage, implementation, evidence, and autonomous merge
- .agents/skills/gh/SKILL.md | laqieer | current | GitHub CLI skill for agent command invocation, structured output, pagination, and API fallbacks
- AGENTS.md | laqieer | current | Repository governance and engineering-skill configuration pointers
- docs/agents/issue-tracker.md | laqieer | current | GitHub issue tracker, ticket operations, and Wayfinder conventions
- docs/agents/triage-labels.md | laqieer | current | Default engineering-skill triage roles and GitHub label mapping
- docs/agents/domain.md | laqieer | current | Single-context domain-document consumer rules and configuration maintenance
- .github/PULL_REQUEST_TEMPLATE.md | laqieer | template | PR checklist template shape referenced by CONTRIBUTING.md
- CHANGELOG.md | laqieer | current | Human-readable changelog; its Unreleased section is rendered deterministically from changelog_fragments/*.json (issue #9)
- changelog_fragments/README.md | laqieer | current | Machine changelog-fragment schema, authoring, and validation/render/write contract (issue #9)
- docs/README.md | laqieer | current | Documentation index: learning paths and full document list/status
- docs/documentation-inventory.md | laqieer | current | This file: exact-coverage Markdown inventory consumed by scripts/check_docs.py
- docs/external-link-registry.md | laqieer | current | External-URL host/prefix ownership+status registry consumed by scripts/check_docs.py
- docs/multilingual_docs.md | laqieer | current | Trilingual (en, ja, zh-Hans) README, core docs, and GitHub Wiki synchronization contract (issue #627)
- docs/ja/README.md | laqieer | current | Synchronized Japanese (ja) documentation index governed by docs/i18n/manifest.json (issue #627)
- docs/ja/quickstart.md | laqieer | current | Synchronized Japanese (ja) quick-start guide governed by docs/i18n/manifest.json (issue #627)
- docs/ja/architecture.md | laqieer | current | Synchronized Japanese (ja) architecture overview governed by docs/i18n/manifest.json (issue #627)
- docs/ja/framework-support.md | laqieer | current | Synchronized Japanese (ja) framework support matrix governed by docs/i18n/manifest.json (issue #627)
- docs/ja/project-governance.md | laqieer | current | Synchronized Japanese (ja) project governance guide governed by docs/i18n/manifest.json (issue #627)
- docs/ja/migration-from-decomp.md | laqieer | current | Synchronized Japanese (ja) decomp-to-modern migration guide governed by docs/i18n/manifest.json (issue #627)
- docs/ja/issue-resolution-policy.md | laqieer | current | Synchronized Japanese (ja) issue resolution policy governed by docs/i18n/manifest.json (issue #627)
- docs/ja/multilingual_docs.md | laqieer | current | Synchronized Japanese (ja) multilingual documentation sync reference governed by docs/i18n/manifest.json (issue #627)
- docs/ja/CONTRIBUTING.md | laqieer | current | Synchronized Japanese (ja) contribution guide governed by docs/i18n/manifest.json (issue #629)
- docs/ja/generated_data_tutorial.md | laqieer | current | Synchronized Japanese (ja) generated-data authoring tutorial governed by docs/i18n/manifest.json (issue #629)
- docs/ja/starter_features.md | laqieer | current | Synchronized Japanese (ja) starter features guide governed by docs/i18n/manifest.json (issue #629)
- docs/ja/localization.md | laqieer | current | Synchronized Japanese (ja) localization reference governed by docs/i18n/manifest.json (issue #629)
- docs/ja/debugtools.md | laqieer | current | Synchronized Japanese (ja) debug-tools user guide and reference governed by docs/i18n/manifest.json (issue #629)
- docs/ja/archival-decomp.md | laqieer | current | Synchronized Japanese (ja) archival decomp guide governed by docs/i18n/manifest.json (issue #629)
- docs/ja/gba-playtest.md | laqieer | current | Synchronized Japanese (ja) gba-playtest harness guide governed by docs/i18n/manifest.json (issue #629)
- docs/zh-Hans/README.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) documentation index governed by docs/i18n/manifest.json (issue #627)
- docs/zh-Hans/quickstart.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) quick-start guide governed by docs/i18n/manifest.json (issue #627)
- docs/zh-Hans/architecture.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) architecture overview governed by docs/i18n/manifest.json (issue #627)
- docs/zh-Hans/framework-support.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) framework support matrix governed by docs/i18n/manifest.json (issue #627)
- docs/zh-Hans/project-governance.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) project governance guide governed by docs/i18n/manifest.json (issue #627)
- docs/zh-Hans/migration-from-decomp.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) decomp-to-modern migration guide governed by docs/i18n/manifest.json (issue #627)
- docs/zh-Hans/issue-resolution-policy.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) issue resolution policy governed by docs/i18n/manifest.json (issue #627)
- docs/zh-Hans/multilingual_docs.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) multilingual documentation sync reference governed by docs/i18n/manifest.json (issue #627)
- docs/zh-Hans/CONTRIBUTING.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) contribution guide governed by docs/i18n/manifest.json (issue #629)
- docs/zh-Hans/generated_data_tutorial.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) generated-data authoring tutorial governed by docs/i18n/manifest.json (issue #629)
- docs/zh-Hans/starter_features.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) starter features guide governed by docs/i18n/manifest.json (issue #629)
- docs/zh-Hans/localization.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) localization reference governed by docs/i18n/manifest.json (issue #629)
- docs/zh-Hans/debugtools.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) debug-tools user guide and reference governed by docs/i18n/manifest.json (issue #629)
- docs/zh-Hans/archival-decomp.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) archival decomp guide governed by docs/i18n/manifest.json (issue #629)
- docs/zh-Hans/gba-playtest.md | laqieer | current | Synchronized Simplified Chinese (zh-Hans) gba-playtest harness guide governed by docs/i18n/manifest.json (issue #629)
- docs/architecture.md | laqieer | current | Concise architecture map + later-integration-slot pointers
- docs/framework-support.md | laqieer | current | Supported hosts/toolchains/targets/outputs matrix
- docs/project-governance.md | laqieer | current | Contribution/security/copyright/credits/compatibility governance entry point
- docs/quickstart.md | laqieer | current | Setup guide: modern default build + archival --legacy path
- docs/migration-from-decomp.md | laqieer | current | Bridge guide: old decomp-base/agbcc workflow -> modern framework
- docs/archival-decomp.md | laqieer | current | Archival-lane decomp-matching workflow, setup, and asset-extraction references
- docs/workflow-pilot.md | laqieer | current | Frozen workflow-efficiency baseline, event/evidence protocol, lifecycle, and bounded exact-SHA handoffs (issues #176/#177/#178)
- docs/ownership-probe-foundation.md | laqieer | current | Confined native Make/registry execution authority, aggregate bounds, source admission and downstream #180/PR186 seam (issue #206)
- docs/platform-runtime-storage.md | laqieer | current | Complete sealed platform bodies, bounded streaming and owned-file cleanup without execution authority (issue #279)
- docs/ownership-probe-producers.md | laqieer | current | Live producer rendezvous, output/source isolation, native remakes and cumulative resource lifetime (issue #225)
- docs/ownership-probe-dependencies.md | laqieer | current | Confined dependency-only C preprocessing, header provenance and real Make publication (issue #228)
- docs/release-migration-template.md | laqieer | template | Unfilled scaffolding for a future version-to-version migration guide
- docs/config_identity.md | laqieer | current | Config surface + ROM identity fingerprint reference (issue #8)
- docs/project_selection.md | laqieer | current | Explicit project/profile input providers, isolated outputs and TC-PROJECT-SELECTION-001
- docs/save_format.md | laqieer | current | Save format + compatibility gate reference (issue #2)
- docs/id_space.md | laqieer | current | Extensible ID space DEFAULT vs ACTIVE contract reference (issue #10)
- docs/debugtools.md | laqieer | current | Debug-tools tester user guide/manual and engineering reference: action registry, hotkey hub, bounded chapter/skirmish selector, save fixtures, diagnostics, lifecycle/release safety, and non-goals (issues #11/#123/#127/#128/#599/#610/#621)
- docs/debug_save_fixtures.md | laqieer | current | Typed volatile save-fixture isolation, confirmation, game-control, write-block, and recovery contract (issue #128)
- docs/generated_data.md | laqieer | current | Full generated-data platform design/reference (issue #5)
- docs/generated_data_tutorial.md | laqieer | current | Contributor-facing generated-data authoring walkthrough
- docs/starter_features.md | laqieer | current | Four default-off starter flags, typed mechanics/content API, QoL, and runtime matrices (issue #6)
- docs/aoe.md | laqieer | current | Typed bounded AoE targeting/effects, shared item/action/AI seam, and default-off reference (issue #42)
- docs/autoplay.md | laqieer | current | Transient typed blue controller/telemetry, bounded semantic outcomes, optional Charge command, accelerated-fidelity profile, objectives, and default-off strategy profiles (issues #85/#86/#87/#88/#89/#90)
- docs/custom_spell_effects.md | laqieer | current | Default-off typed custom spell runtime, strict package adapter, authoring contract, and tester procedures (issues #77/#78)
- docs/portrait_resolver.md | laqieer | current | Typed character/class/chapter/flag portrait and minimug resolver with legacy fallback (issue #35)
- docs/community_asset_coverage.md | laqieer | current | Authoritative community asset-family ownership, build/runtime seam, provenance boundary, and gap catalog (issue #59)
- docs/asset_manifest.md | laqieer | current | Versioned source-owned asset manifest, ownership dependency generation, and adapter contract (issue #60)
- docs/battle_animation_packages.md | laqieer | current | Strict versioned community battle-animation text/PNG package adapter (issue #62)
- docs/portrait_packages.md | laqieer | current | Strict formatted portrait package, generated FaceData registration, and tester procedure (issue #63)
- docs/tmx_map_layouts.md | laqieer | current | Fail-closed Tiled TMX map-layout subset, source workflow, and compatibility boundary (issue #64)
- docs/map_quality_lint.md | laqieer | current | Declarative rule-driven map quality linter and auto-fixer CLI for .mar/.tmx maps (issue #617)
- docs/custom_terrains.md | laqieer | current | Custom map-tile quantization CLI and generic custom terrain extension seam TERRAIN_CUSTOM_0..14 (issue #708)
- docs/custom_map_tilesets.md | laqieer | current | GBA FE8 map tileset hardware specification, brand-new custom tileset authoring pipeline, and chapter asset slots 236..255 (issue #709)
- docs/bgm_routing.md | laqieer | current | Typed BGM context routing, action selectors, and preserve/continue policy
- docs/audio.md | laqieer | current | Default-off HQ MP2K PCM mixer configuration, resource, and runtime contract (issue #83)
- docs/flashcart.md | laqieer | current | Flashcart-safety gates for autosave suppression, ROM header masking, and EZ-FLASH OMEGA builds (issue #558)
- docs/unit_stat_debug_menu.md | laqieer | current | Feature-gated map unit stat balance debug menu for Blue/Red/Green/4P units in RAM (issue #578)
- docs/story_autoplay.md | laqieer | current | Default-enabled Story Auto-Play Config option and live in-dialogue L toggle (issue #710)
- docs/ui_presentation_registry.md | laqieer | current | Typed UI presentation manifests and bounded presentation-resource registry
- docs/test-cases/README.md | laqieer | current | Indexed tester-facing case catalog, schema, and staged coverage lifecycle
- docs/test-cases/template.md | laqieer | template | Reusable tester-facing case procedure template
- docs/test-cases/foundation.md | laqieer | current | Tester procedure for the catalog and checker foundation (issue #54)
- docs/test-cases/core-framework.md | laqieer | current | Core framework and authoring procedures, profiles, negatives, save expectations, and automation (issue #57)
- docs/test-cases/debugtools.md | laqieer | current | Bounded selector, typed diagnostics, cursor-selected unit editor, and music-preview procedures, negatives, save neutrality, and automation (issues #123/#127/#125/#126)
- docs/test-cases/localization.md | laqieer | current | Indexed localization and locale-persistence procedures, profiles, negatives, and semantic automation (issue #56)
- docs/test-cases/linker-reports.md | laqieer | current | Real modern map/ELF overlay and CJK headroom regression procedure (issue #478)
- docs/test-cases/presentation-audio-utility.md | laqieer | current | Tester procedures for portrait, sound-room, BGM, presentation, manifest, and utility seams (issue #58)
- docs/test-cases/optional-gameplay.md | laqieer | current | Indexed optional gameplay procedures, profiles, negatives, save expectations, and automation (issue #55)
- docs/test-cases/audio.md | laqieer | current | Indexed optional HQ PCM mixer procedure, profiles, negatives, and audio criterion (issue #83)
- docs/test-cases/flashcart.md | laqieer | current | Indexed flashcart-safety and EZ-FLASH OMEGA tester procedures (issue #558)
- docs/test-cases/unit-stat-debug-menu.md | laqieer | current | Indexed map unit stat debug menu tester procedure TC-UNITSTAT-001 (issue #578)
- docs/test-cases/muzaipixel-fallback.md | laqieer | current | Indexed MuzaiPixel CJK missing-glyph fallback tester procedure TC-FONTS-MUZAIPIXEL-001 (issue #655)
- docs/test-cases/story-autoplay.md | laqieer | current | Indexed Story Auto-Play Config and dialogue toggle tester procedure TC-UI-STORY-AUTOPLAY-001 (issue #710)
- docs/test-cases/patch-release.md | laqieer | current | Indexed BPS artifact validation/application and fail-closed input procedures (issue #49)
- docs/test-cases/autoplay.md | laqieer | current | Controller smoke, bounded termination, Charge delegation, and accelerated-fidelity procedures (issues #85/#86/#87/#88)
- docs/test-cases/asset-authoring.md | laqieer | current | Indexed source-asset adapter procedure, controls, runtime evidence, and cleanup (issue #62)
- docs/test-cases/map-lint.md | laqieer | current | Indexed rule-driven map quality linter and auto-fixer procedure TC-ASSETS-MAP-LINT-001 (issue #617)
- docs/test-cases/workflow-governance.md | laqieer | current | Indexed trusted/immediate-push, WIP visibility, CI-wait, manual-handoff, stacked-CI, pilot-baseline, sibling-family review, metadata-edit, and safe completed-worktree cleanup procedures (issues #93/#169/#171/#176/#177/#179/#207/#208)
- docs/test-cases/codeql-alerts.md | laqieer | current | Link Arena and confirmed CodeQL alert regression procedures (issue #84)
- docs/test-cases/debug-save-fixtures.md | laqieer | current | Byte-level volatile save-fixture isolation and recovery procedure (issue #128)
- docs/localization.md | laqieer | current | Stable locale/message IDs, catalog authoring, prefs/UI, budgets, and runtime matrices (issue #18)
- docs/patch_release.md | laqieer | current | Trusted BPS-only maximal-profile artifact and local verification contract (issue #49)
- docs/game_localization_catalog.md | laqieer | current | Full-game FE8U-indexed CJK catalog generation, bounded runtime, and synthetic link gate
- docs/game_locale_sources.md | laqieer | current | Maintainer reference for pinned FE8J/FE8CN imports, verified FE8U mappings, fallbacks, and regeneration gates
- docs/game_locale_text_edits.md | laqieer | current | Generated ledger for reviewed original FE8J/FE8CN text edits and direct-import coverage
- texts/locales/source/febuilder/README.md | laqieer | current | Provenance note for the pinned FEBuilder text-ID source snapshot
- docs/cjk_fonts.md | laqieer | current | Maintainer reference for licensed Noto inputs, deterministic CJK font assets, budgets, and verification
- docs/upstream-porting.md | laqieer | current | Canonical upstream-port tracking tooling reference (issue #12)
- docs/issue-resolution-policy.md | laqieer | current | Wave 0 issue closure / review / legal-boundary governance baseline
- docs/release_process.md | laqieer | current | Local deterministic archive and candidate-tree technical command reference
- docs/public_api_policy.md | laqieer | current | Public API/SemVer scope and branch/tag conventions for this pre-1.0 project (issue #9)
- docs/migration_registry.md | laqieer | current | EXPANSION_SAVE_COMPAT_EPOCH transition registry: mechanical-vs-manual migrations (issue #9)
- docs/release_closure_candidate.md | laqieer | evidence | Issue #9 closure-candidate evidence report; not a closure claim or publication approval
- docs/gba-playtest-semantic-evidence.md | laqieer | evidence | Issue #159 language/More semantic-evidence and budget-refresh provenance
- docs/gba-playtest-issue157-evidence.md | laqieer | evidence | Issue #157 map from source-text audit IDs to compiled, generated, and host-driver evidence
- docs/dump_extraction_plan.md | laqieer | historical | Now-completed dump/ raw-blob-to-source extraction workflow
- docs/lz_suffix_diagnostic.md | laqieer | historical | Point-in-time hidden-asset LZ diagnostic technique
- docs/tsa_audit.md | laqieer | historical | Point-in-time tilemap (TSA) data audit snapshot
- docs/banim_asset_extraction.md | laqieer | historical | Battle-animation asset extraction workflow record
- docs/Banim_AnimScr_Decompilation_Report.md | laqieer | historical | Battle-animation script decompilation report
- docs/Banim_TSA_Preservation_Report.md | laqieer | historical | Battle-animation TSA preservation report
- githooks/README.md | laqieer | subsystem-reference | Local git-hook build/shiftability gates
- preview/README.md | laqieer | subsystem-reference | Repository social-preview banner and TSA preview images (preview-only, not part of the ROM build)
- reports/baseline/README.md | laqieer | subsystem-reference | baseline.json machine-readable matching-build evidence contract
- reports/modernize/inventory.md | laqieer | generated | Auto-generated modern-compiler blocker inventory (scripts/modernize/audit.py)
- reports/blob_extraction_classification.md | laqieer | generated | Auto-generated blob extraction classification (scripts/classify_blob.py)
- reports/detailed_dump_analysis.md | laqieer | historical | Resolved point-in-time analysis of former dump/ binary files
- reports/dump_conversion_report.md | laqieer | historical | Point-in-time dump/ .incbin-to-source conversion tracking report
- reports/dump_incbin_resources.md | laqieer | historical | Point-in-time dump/ .incbin resource extraction count/listing
- reports/dump_resources_list.md | laqieer | historical | Point-in-time per-symbol dump/ resource classification table
- reports/generated_data_manifest.md | laqieer | generated | Auto-generated generated-data platform table/record manifest
- reports/generated_data_bundle_inventory.md | laqieer | generated | Auto-generated chapterbundle table inventory
- reports/generated_data_chapterobjectives_inventory.md | laqieer | generated | Auto-generated chapterobjectives table inventory
- reports/generated_data_autoplaystrategies_inventory.md | laqieer | generated | Auto-generated autoplay strategy registry and assignment inventory
- reports/generated_data_characters_inventory.md | laqieer | generated | Auto-generated characters table inventory
- reports/generated_data_classes_inventory.md | laqieer | generated | Auto-generated classes table inventory
- reports/generated_data_eventlists_inventory.md | laqieer | generated | Auto-generated eventlists table inventory
- reports/generated_data_eventscripts_inventory.md | laqieer | generated | Auto-generated eventscripts table inventory
- reports/generated_data_items_inventory.md | laqieer | generated | Auto-generated items table inventory
- reports/generated_data_movecost_inventory.md | laqieer | generated | Auto-generated movecost table inventory
- reports/generated_data_shops_inventory.md | laqieer | generated | Auto-generated shops table inventory
- reports/generated_data_supports_inventory.md | laqieer | generated | Auto-generated supports table inventory
- reports/generated_data_terrainstats_inventory.md | laqieer | generated | Auto-generated terrainstats table inventory
- reports/generated_data_traps_inventory.md | laqieer | generated | Auto-generated traps table inventory
- reports/generated_data_units_inventory.md | laqieer | generated | Auto-generated units table inventory
- reports/generated_data_ui_presentation_inventory.md | laqieer | generated | Auto-generated UI presentation manifest inventory
- reports/generated_data_weapontriangle_inventory.md | laqieer | generated | Auto-generated weapontriangle table inventory
- reports/id_space_audit.md | laqieer | generated | Auto-generated DEFAULT ID-space contract audit (issue #10)
- reports/generated_data_issue5_closure.md | laqieer | evidence | Candidate closure evidence mapping for issue #5, not a closure claim
- reports/issue10_closure.md | laqieer | evidence | Candidate closure-mapping evidence for issue #10, not a closure claim
- reports/debugtools_issue11_closure.md | laqieer | evidence | Candidate closure-mapping evidence for issue #11, not a closure claim
- reports/gba_playtest_issue13_closure.md | laqieer | evidence | Candidate closure-mapping evidence for issue #13, not a closure claim
- reports/issue7_documentation_foundation.md | laqieer | evidence | Candidate closure-mapping evidence for issue #7, not a closure claim
- reports/issue17_documentation_audit.md | laqieer | evidence | Candidate closure-mapping evidence for issue #17, not a closure claim
- reports/issue101_documentation_workflow_evidence.md | laqieer | evidence | Local candidate evidence for issue #101 documentation/workflow-policy test migration
- reports/issue6_closure.md | laqieer | evidence | Historical issue #6 Sprint 2 candidate closure evidence; current contract is docs/starter_features.md
- reports/issue6_foundation_evidence.md | laqieer | evidence | Historical issue #6 Sprint 1 foundation/runtime evidence
- reports/issue18_idspace_active_cap_dag_closure.md | laqieer | evidence | Issue #18 active-cap dependency-DAG remediation evidence
- reports/issue18_localization_closure.md | laqieer | evidence | Historical issue #18 sprint evidence and superseding addenda
- reports/itemexpansion_gate_order_race_diagnosis.md | laqieer | evidence | Point-in-time item-expansion gate-order race diagnosis
- scripts/symdoc.md | laqieer | subsystem-reference | Symbol-renaming tooling reference
- scripts/linker_report/README.md | laqieer | subsystem-reference | Deterministic linker .map memory-budget report tooling
- scripts/modernize/README.md | laqieer | subsystem-reference | Modern-compiler blocker audit tooling reference
- scripts/shiftcheck/README.md | laqieer | subsystem-reference | ROM shiftability-harness reference
- scripts/shiftcheck/tas/README.md | laqieer | subsystem-reference | Full-game TAS shiftability validation reference
- scripts/texttools/multilang_codec/README.md | laqieer | subsystem-reference | Deterministic multilingual Huffman codec format, decoder contract, and focused tests
- fonts/cjk/THIRD_PARTY_NOTICES.md | laqieer | subsystem-reference | Vendored Noto CJK font copyright, license, source, and immutable pin notices
- fonts/muzaipixel/THIRD_PARTY_NOTICES.md | laqieer | subsystem-reference | MuzaiPixel OFL-1.1 missing-glyph subset copyright, license, source, and immutable pin notices (issue #655)
- tools/gba-playtest/README.md | laqieer | subsystem-reference | Headless libmGBA playtest fingerprint tooling reference
<!-- DOCS-INVENTORY:END -->

## Notes

- `owner` is maintainer/DRI (directly-responsible-individual) routing
  metadata: the person accountable for this file's content and who to
  route questions/reviews to. It records human responsibility, **not**
  automated GitHub review enforcement, and it is **not** a claim of
  per-file solo authorship.
- This `owner` field is independent of `.github/CODEOWNERS`. Only paths
  that `.github/CODEOWNERS` explicitly lists get any automatic
  reviewer-request behavior from GitHub; as of this writing that file
  lists a small, specific set of protected baseline/fingerprint and
  artifact-governance paths (see that file directly for the current
  list), not every path in this inventory. A file's `owner` here does
  not imply -- and must never be read as implying -- that the same path
  is also matched by a `.github/CODEOWNERS` rule.
- Adding a new Markdown file anywhere in this repository requires adding
  an entry here in the same change, or `scripts/check_docs.py --check`
  fails. Deleting a Markdown file requires removing its entry.
- This inventory does not record line counts, byte counts, or any other
  value that drifts on every unrelated edit -- only the path/owner/status/
  scope quadruple, which is stable unless the file's actual role changes.
