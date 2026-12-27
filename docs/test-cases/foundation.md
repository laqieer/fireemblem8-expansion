# Catalog foundation cases

## TC-CATALOG-001: Tester-case catalog foundation

- **Feature / originating issue:** `tester-case-catalog` /
  [issue #54](https://github.com/laqieer/fireemblem8-expansion/issues/54).
- **Supported configuration or artifact:** clean source checkout with Python
  3; no ROM, emulator, artifact, optional feature profile, or save state.
- **Prerequisites and clean starting state:** run from the repository root
  with `docs/test-cases/` and `scripts/check_docs.py` present.

### Actions

1. Read the [catalog index](README.md), [case template](template.md), and
   [`registry.json`](registry.json).
2. Run `python3 -m unittest scripts.docs_check_tests.test_check_docs -v`.
3. Run `python3 scripts/check_docs.py --check`.

### Expected result

The registry exposes distinct feature and case records, this procedure is
addressable through its stable ID, and both commands accept the valid complete
catalog.

### Negative control

The focused fixtures reject malformed or duplicate IDs, unknown feature/case
ownership, missing document/anchor/reference links, empty or success-shaped
required fields, unmapped automation/manual-only evidence, an
excluded/retired feature without a reason, and a missing expected feature in
future `complete` mode.

### Interactions and save compatibility

This depends on issue #53's tester-facing-case contract. The #55 through #58
feature-family entries are present and complete coverage is enforced. It has
no runtime feature interaction and changes no save bytes, migration, or
compatibility epoch.

### Automation

`python3 -m unittest scripts.docs_check_tests.test_check_docs -v` exercises
the schema's positive and negative fixtures. `python3 scripts/check_docs.py
--check` validates the repository registry with the existing documentation
checker. No manual-only criterion applies.

### Cleanup and limitations

No cleanup is required. This case validates the generic catalog/checker seam
and its fail-closed all-current-feature coverage assertion.

## TC-TEST-QUALITY-001: Meaningful test-evidence policy rejects semantic mutations

- **Feature / originating issue:** `meaningful-test-evidence-policy` /
  [issue #100](https://github.com/laqieer/fireemblem8-expansion/issues/100).
- **Reference docs:** the canonical policy lives in the
  [development workflow](../../.github/skills/development-workflow/SKILL.md#meaningful-test-evidence)
  and is mirrored by the
  [project instructions](../../.github/copilot-instructions.md#meaningful-test-evidence).
  This procedure links to those references rather than duplicating their
  policy prose.
- **Supported configuration or artifact:** clean source checkout with Python
  3; no ROM, emulator, artifact, optional feature profile, or save state.
- **Prerequisites and clean starting state:** start in the repository root
  with the referenced policy files, `docs/test-cases/`, and
  `scripts/docs_check_tests/` present.

### Actions

1. Read the referenced policy surfaces and this case's
   [`registry.json`](registry.json) record.
2. Run `python3 -m unittest scripts.docs_check_tests.test_development_workflow_skill -v`.
3. Run `python3 -m unittest scripts.docs_check_tests.test_check_docs -v`.
4. Run `python3 scripts/check_docs.py --check --check-examples`.
5. For [issue #481](https://github.com/laqieer/fireemblem8-expansion/issues/481),
   run the following host-side workflow regression cases:

   ```sh
   python3 -m unittest \
     tests.workflows.test_build_ci_topology.ConsolidatedBuildTopologyTests.test_worker_blocks_can_precede_other_job_fields \
     tests.workflows.test_build_ci_topology.ConsolidatedBuildTopologyTests.test_blank_lines_cannot_hide_step_fields \
     tests.workflows.test_build_ci_topology.ConsolidatedBuildTopologyTests.test_literal_run_scripts_preserve_blank_lines \
     tests.workflows.test_build_ci_topology.ConsolidatedBuildTopologyTests.test_blank_lines_cannot_hide_run_commands \
     tests.workflows.test_build_ci_topology.ConsolidatedBuildTopologyTests.test_every_combined_worker_has_a_closed_execution_context \
     tests.workflows.test_build_ci_topology.ConsolidatedBuildTopologyTests.test_execution_context_key_syntax_bypasses_fail_closed \
     tests.upstream_port.test_verify.VerifyCliCwdTests.test_target_execution_context_is_closed_before_dry_run \
     tests.upstream_port.test_verify.VerifyCliCwdTests.test_worker_order_regressions_accept_reordered_workflow \
     tests.upstream_port.test_verify.VerifyCliCwdTests.test_worker_mapping_order_preserves_target_gate_equivalence \
     tests.upstream_port.test_verify.VerifyCliCwdTests.test_metadata_adapter_parsed_contract_rejects_extra_shell_and_python_behavior \
     tests.upstream_port.test_verify.VerifyCliCwdTests.test_target_literal_blocks_reject_shallow_tabs \
     tests.upstream_port.test_verify.VerifyCliCwdTests.test_target_rejects_misindented_job_fields_at_each_boundary
   ```
6. Exercise the source-backed review-family binding with
   `python3 -m unittest scripts.workflow_pilot.tests.test_review_subjects.BuildTopologyFamilyTests -v`.

### Expected result

The three policy surfaces parse to the same canonical AST. Explicit
whitespace, line-wrap, `behavior`/`behaviour`, ordering, and level-1
terminator variations remain valid; the commands report no findings.
For each Build worker, moving `env` or `steps` as a whole, or swapping the
runner and timeout fields, retains the same workflow contract and gate
equivalence. The step sequence itself remains ordered. Blank lines in literal
`run` blocks retain the full script and command sequence, including when a
blank line has less indentation than the surrounding shell commands.
The same order-regression tests pass when the source workflow already has
`steps` or `env` before the other direct fields in any worker job.
The review-family binding reports separate source-parser observations for both
order consumers and each worker, every target job boundary, and the
source-backed step and literal-script members. Historical origins are tested
directly, so they need not contain candidate-added regression methods. Each
real target consumer must accept equivalent `steps` and `env` reordering;
rejecting either is a failing semantic observation, not an unavailable probe.
Equivalent job-field reordering preserves its finite source model.
All eight Build jobs reject misindented execution fields after the job header,
before steps, and after steps in the target dry-run verifier.
For [issue #496](https://github.com/laqieer/fireemblem8-expansion/issues/496),
the target verifier accepts space-only blanks and properly indented tabs in
literal blocks, but rejects tabs before the content indentation inferred from
the first content line, including when that indentation exceeds eight spaces.
Seven-space literal content and an initial tab at that indentation remain valid.
Shallower trailing YAML comments remain valid; additional script content after
such a comment is rejected. CRLF blank lines retain subsequent commands, and
leading blank lines cannot exceed the inferred content indentation. Dedented
nonbreaking-space content is rejected, and repeated CR line breaks cannot
hide a subsequent command. Equivalent CRLF in the workflow metadata adapter
retains its parsed contract; invalid adapter lexical and extra-command
mutations still reject. External Bash helpers retain their raw lexical checks.
The source-backed family runs the literal controls and actual adapter test
against their respective review origins and the candidate. Added Build jobs
between older origins and the candidate remain a cross-model family hold until
their origin and candidate obligations are reconciled.

### Negative control

The focused policy regression rejects each prohibited-category removal,
permission and polarity inversion, contradictory rationale detail, unexpected
paragraph, duplicate or lower-level policy heading, Markdown markup, and
invalid syntax. These mutations preserve enough surrounding text to prove the
semantic parser rather than a raw phrase search is enforcing the contract.
Before the #481 fix, the worker-order regressions reject equivalent mappings.
Before the #496 fix, malformed shallow tab-only lines are accepted by the
target verifier.
Before the adapter-test correction, its CRLF subcase incorrectly rejects a
workflow whose normalized input is identical to the accepted baseline.
Before the regression-test correction, moving `host-tests.steps` first makes
both worker-order test cases fail even though both validators accept the
equivalent workflow.
Changed runners or timeouts, duplicate keys, additional execution fields,
unsupported key syntax and altered permissions remain rejected after the fix.
The prior candidate accepted 1- and 3-space fields after steps in all eight
jobs; the older baseline also accepted those fields directly after headers.
Blank lines with varying whitespace must not hide an advisory step field or
turn the full-game localization gate into a success.
Adding `exit 73` after a shallow blank in the real full-game width script must
lose exact full-game evidence and change the upstream-port workflow contract.
Before the script-extraction fix, both parsers silently omit that command.
The family controls also reject the original ASCII and Unicode boundary
predicates, each original order-sensitive parser, and an unsafe target
accepted without equivalence validation. The frozen pre-fix verifier is a
negative control: each target-consumer observation detects its rejection of
equivalent reordering, while the candidate passes the same probes. Missing
helper inputs or ambiguous step identities block the binding rather than
creating a passing observation.

### Interactions and save compatibility

This is issue #100's host-side governance foundation and depends on issue
#54's catalog seam. It has no gameplay, optional-profile, localization,
generated-data, or save interaction; it changes no save bytes, migration, or
compatibility epoch. It does not perform issue #101's duplicate-policy
cleanup.

### Automation

`python3 -m unittest scripts.docs_check_tests.test_development_workflow_skill
-v` executes the positive and mutation cases. `python3 -m unittest
scripts.docs_check_tests.test_check_docs -v` validates the registry and anchor.
`python3 scripts/check_docs.py --check --check-examples` validates the
repository documentation and named examples. No manual-only criterion applies.
The #481 commands exercise the topology validator and upstream-port verifier
against in-memory permutations and temporary target checkouts. The
`BuildTopologyFamilyTests` command executes the actual staged family probes
against temporary Git snapshots, including separate negative controls.

### Cleanup and limitations

No cleanup is required. This case covers the policy documentation and
host-side semantic mutations only; it does not prove target-ROM behavior or
complete current-feature catalog coverage.

## TC-DOCS-I18N-001: Multilingual README, docs, and Wiki sync enforces trilingual parity

- **Feature / originating issue:** `multilingual-documentation-sync` /
  [issue #627](https://github.com/laqieer/fireemblem8-expansion/issues/627),
  [issue #630](https://github.com/laqieer/fireemblem8-expansion/issues/630),
  [issue #637](https://github.com/laqieer/fireemblem8-expansion/issues/637),
  [issue #653](https://github.com/laqieer/fireemblem8-expansion/issues/653).
- **Reference doc:** [`docs/multilingual_docs.md`](../multilingual_docs.md).
- **Supported configuration or artifact:** clean source checkout with Python
  3; no ROM, emulator, artifact, optional feature profile, or save state.
- **Prerequisites and clean starting state:** start in the repository root
  with `docs/i18n/manifest.json`, `docs/i18n/wiki_portal.json`,
  `scripts/docs_i18n.py`, `scripts/check_docs.py`, and
  `examples/restoration-of-grado/wiki/generate_wiki.py` present.

### Actions

1. Inspect `docs/i18n/manifest.json`, `docs/i18n/wiki_portal.json`, and the
   trilingual README/doc mirrors (`README.md`, `README.ja.md`,
   `README.zh-Hans.md`, `docs/ja/*.md`, `docs/zh-Hans/*.md`).
2. Run `python3 scripts/docs_i18n.py --check`.
3. Run `python3 -m unittest scripts.docs_check_tests.test_docs_i18n -v`.
4. Run `python3 scripts/check_docs.py --check --check-examples`.
5. Run `python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_*.py' -v`
   and `python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate`.

### Expected result

All registered `en`, `ja`, and `zh-Hans` document sets pass reciprocal
language-switcher, heading-hierarchy, fenced-code, inline technical-token,
table-geometry, canonical internal/external link, locale-preferred internal
link, issue/case reference, and locale script-hygiene checks. All 112
generated Wiki pages (including single-source `Home.md`, `Home-JA.md`,
`Home-ZH.md`, `Projects-Built-on-FE8-Expansion.md`,
`Projects-Built-on-FE8-Expansion-JA.md`,
`Projects-Built-on-FE8-Expansion-ZH.md`, and `_Sidebar.md`) resolve every
repository blob/raw link (including `preview/social-preview.png`) and internal
Wiki target deterministically with zero findings.

### Negative control

`scripts/docs_check_tests/test_docs_i18n.py` injects concrete mutations on
temporary Git repositories and asserts each fails closed: missing/orphan
translations under `docs/ja/` or root `README.<loc>.md`, untranslated docs
referenced by `docs/i18n/wiki_portal.json` (including `template_doc`),
missing/invalid `social_preview_image`, missing `raw/master/...` preview targets,
invalid/CJK-leaking `banner_alt`, missing `template_*` portal keys, broken/asymmetric language
switchers, heading level/count drift, altered fenced code commands, altered
inline technical tokens, table row/column mismatches, unescaped pipe
characters in rendered showcase table cells, links falling back to English
when a localized mirror exists, wrong-language Wiki Home or Projects showcase
links in README or Home pages, colliding `projects_pages` slugs or empty
`projects_list`, issue/case reference drift, untranslated or cross-script text
leakage, placeholder tokens, broken Wiki portal repository blob links, local
Wiki checkout drift (`--check-wiki`), and Git diffs touching canonical `en`
docs without updating `ja`/`zh-Hans` (`--check-diff`).

### Interactions and save compatibility

Depends on `scripts/check_docs.py` (issues #7/#17/#54) and
`examples/restoration-of-grado/wiki/generate_wiki.py` (`TC-GRADO-WIKI-001`).
No conflicts (`none`); zero ROM, RAM, configuration, generated-data,
archival-lane, or save-format impact.

### Automation

`python3 -m unittest scripts.docs_check_tests.test_docs_i18n -v`,
`python3 scripts/check_docs.py --check --check-examples`, and
`python3 -B -m unittest discover -s examples/restoration-of-grado/wiki -p 'test_*.py' -v`
automate every deterministic assertion. No manual-only criterion applies.

### Cleanup and limitations

Temporary fixture repositories are cleaned up automatically on test exit.
Static structural/token parity plus `--check-diff` catch drift deterministically
without committed hash ledgers, while prose translation idiomaticity remains
reviewed through normal PR review.
