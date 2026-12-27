# Deterministic CJK font assets

This directory contract supplies the final Japanese and Simplified Chinese
system/talk glyph bitmaps used by the modern UTF-8 renderer. Final assets are
FEHRR-first: the original FE8J (`glyph/fe8j`) and FE8CN (`glyph/fe8cn`) glyph
bitmaps and width records win whenever they cover a scalar. For scalars absent
from FEHRR, `EXPANSION_MUZAIPIXEL_FALLBACK` (default `1`, issue
[#655](https://github.com/laqieer/fireemblem8-expansion/issues/655); see
[`docs/test-cases/muzaipixel-fallback.md`](test-cases/muzaipixel-fallback.md))
selects crisp hand-crafted 2bpp pixel glyphs derived from
[`DWNfonts/MuzaiPixel`](https://github.com/DWNfonts/MuzaiPixel) (`OFL-1.1`,
`graphics/fonts/muzaipixel/`), while `--disable-muzaipixel-fallback`
(`EXPANSION_MUZAIPIXEL_FALLBACK=0`) retains the immutable FEBuilderGBA/Noto
baseline. Bare `make` does not invoke FEHRR, FEBuilderGBA, .NET, a GUI, the
network, or a system font lookup.

## Resource index storage

The host tools accept the existing plain JSON representation and the version-1
`cjk-resource-index` envelope for `fonts/cjk/fehrr-sources.json` and
`fonts/cjk/runtime_usage.json`. Both default indexes are packed.
Generation preserves the representation already present. Both
formats decode to the same complete JSON object.
The shared `scripts.fonttools.cjk.resource_index` API provides `decode_index`,
`encode_index(value, packed=False)`, `load_index` and `encode_like_index`.
The last preserves the existing format unless the maintainer operation
explicitly supplies its `packed` keyword.

The envelope has exactly `kind`, `version`, `encoding`, `decoded_bytes` and
`payload` fields. `kind` is `cjk-resource-index`, integer `version` is `1`,
`encoding` is `xz-base64`, integer `decoded_bytes` is the canonical UTF-8 JSON
byte count, and `payload` is base64 of one XZ stream. Encoding uses sorted,
two-space-indented UTF-8 JSON with a final newline and the standard-library XZ
preset 6. Repeated encoding is deterministic within one encoder build; valid
XZ streams can differ across liblzma builds. Generation and same-format
conversion retain validated stored packed bytes when their canonical JSON
is unchanged, avoiding false drift without pinning a new toolchain.
Stored and decoded indexes are
bounded to 4 MiB; XZ decoding has a 64 MiB decoder-memory bound. Unknown fields
or versions, duplicate keys, malformed data, incorrect size/checksum, truncated
or trailing streams and nested envelopes fail explicitly.
Numeric tokens that would become non-finite host values, including exponent
overflow, reject before mutation; representable finite exponents remain valid.
Unpaired surrogate keys or values reject through `ResourceIndexError` before
return or publication. Valid escaped Unicode pairs still round-trip; failed
encoding leaves the previous stored file unchanged.

Logical schema, FEHRR source priority, immutable FEBuilder baseline and
glyph/width/bitmap checks are unchanged. Physical checksums bind the actual
stored representation, not a reconstruction of its decoded JSON. A format
conversion never creates font, content or provenance approval.
Repacking an older valid manifest without a FEHRR priority binding refuses
through the normal typed diagnostic without changing files; conversion does
not invent that missing provenance.

For an explicitly selected index in an owned checkout or fixture:

```bash
make -f cjk_fonts.mk cjk-fonts-prepare-observations
python3 -m scripts.fonttools.cjk --root OWNED_ROOT repack-index --index fehrr --format packed
python3 -m scripts.fonttools.cjk --root OWNED_ROOT repack-index --index runtime-usage --format packed \
    --compile-context build/expansion-modern-locale-en-ja-zh-hans/release/aapcs/selected-text-inputs.json
python3 -m scripts.fonttools.cjk --root OWNED_ROOT check \
    --compile-context build/expansion-modern-locale-en-ja-zh-hans/release/aapcs/selected-text-inputs.json
```

Use `--format plain` to reverse the conversion. The operation validates the
existing compact assets (and generated inventory for runtime usage), prepares
all bytes before writing, and updates only the selected index and its existing
inventory/asset-manifest checksum chain. It does not provide a multi-file
transaction: use an owned, otherwise idle root and inspect every resulting
file. Invalid input is rejected before writes. Do not hand-edit generated
indexes or checksums. Revert a migration through the normal Git delivery path.

Dependencies are the existing CJK tools and Python 3.12 standard library;
there is no new package, service or feature conflict. This host-only interface
changes no atlas, ROM/RAM, locale, configuration identity, save epoch, modern
debug/release or archival behavior. Default-index migrations are independent
dependent contracts [#349](https://github.com/laqieer/fireemblem8-expansion/issues/349)
and [#350](https://github.com/laqieer/fireemblem8-expansion/issues/350).

### TC-CJK-RESOURCE-STORAGE-001: bounded lossless resource indexes

Issue [#348](https://github.com/laqieer/fireemblem8-expansion/issues/348).
Start from a clean source checkout on Linux/CPython 3.12 with the committed CJK
inputs. No ROM, emulator, font-source checkout or manual judgment is needed.

1. Run `python3 -B -m unittest scripts.fonttools.cjk.tests.test_resource_index -v`.
   The test creates an owned temporary source/font fixture, converts both
   indexes through the actual CLI, and runs existing inventory/compact-asset
   consumers against plain and packed inputs.
2. Require complete decoded equality, repeated deterministic encoding,
   unchanged plain bytes and every glyph/width/bitmap byte, valid physical
   checksums, and complete reverse-conversion data in the original format.
   Fresh encoding is deterministic within one encoder build. Unchanged packed
   inputs retain their original streams without recompression, including valid
   alternate streams. Explicit format round trips preserve complete logical
   data, not necessarily the historical compressed bytes.
   Explicit format changes update only the actual physical checksum chain.
   The
   pre-interface FEHRR reader rejects the packed fixture. An explicit plain
   fixture remains the representation control even after default migrations;
   obtain pre-migration plain data from the exact parent Git blob, not by
   assuming the current checkout still stores that index in plain form.
3. Exercise malformed encoding, non-JSON NaN/infinity constants, unknown
   fields/version, non-string payloads, nested envelopes, boolean size/version,
   wrong size, damaged/truncated/trailing streams and oversized expansion.
   Require explicit errors; a corrupt previous index identifies its path,
   and a corrupt owned CLI input must leave every
   existing index/checksum file unchanged. Legacy and schema-2 readers share
   the source-lock schema/repository/commit/tree validation before repacking.
4. In owned roots, exercise both `build_runtime_split_assets` and
   `build_fehrr_priority_assets` with existing plain and packed FEHRR indexes.
   The returned index keeps that representation, and the returned manifest
   hashes its actual emitted bytes. The fallback fixture preserves all twelve
   atlas payloads; a separate supplied FEHRR glyph need not also exist in the
   fallback baseline. A configured blank FEHRR glyph with no visible same-game
   fallback uses the supported baseline reason and remains valid after refresh.
   Runtime-usage catalog, event, portrait and font inputs
   resolve against the requested root, including relative roots, without
   changing the caller's working directory. Missing or untracked literal
   provenance in that root must refuse instead of borrowing the tool checkout.
5. In valid bound legacy/schema-2 roots with each stored representation,
   replace selected scalars without changing their counts. Full-union legacy
   corpora use representable paired-style changes per locale; schema-2 uses
   actual corpus-exclusive scalars to isolate each of the four assets. The
   preview must verify every changed and unchanged selection, including
   Chinese fallback from Japanese sources. Both the priority builder and
   writer must refuse before changing any atlas, index or manifest output. An
   unchanged bound selection must still build and publish its complete valid
   output. The source-backed generator controls below create these owned
   fixtures and also reject count-only comparison and writer-bypass mutations.
6. For [#506](https://github.com/laqieer/fireemblem8-expansion/issues/506),
   run `python3 -B -m unittest
   scripts.workflow_pilot.tests.test_cjk_subjects.CjkSubjectTests.test_root_validator_changes_have_real_generated_source_evidence
   scripts.workflow_pilot.tests.test_cjk_subjects.CjkSubjectTests.test_schema2_packed_reader_and_inventory_drift_use_their_real_predicates -v`.
   Both root-validator mutations must produce a drift contract violation;
   the existing inventory-format mutation must also remain detectable. The
   generated-family positive still requires every role, including both
   inventory formats and both missing-source checks. This is host evidence,
   not a claim that CI timeouts cannot recur.

The priority refresh uses the existing canonical runtime-split producer and
retains its source-coverage-change refusal. Legacy schema-1 assets remain
readable; an explicit priority regeneration emits the current validated
schema-2 asset manifest rather than the obsolete incompatible writer shape.
This is independent of the plain/packed resource-index representation and
does not convert committed defaults.

The automation is the codec module above plus actual package/inventory/CLI
consumers, not a raw-source assertion. It removes only its owned temporary
files and never converts stock inputs. All existing source/schema/provenance
checks remain required. This is storage evidence, not font-art, selected-game,
rendered-text or supported ROM-profile qualification.

The existing review-family `cjk-resource-index` binding exercises direct
wire, generated-owner/output/consumer/drift and plain/packed resource
predicates. Run
`python3 -B -m unittest scripts.workflow_pilot.tests.test_cjk_subjects -v`
for its complete-source, real numeric/stream mutation and
semantics-preserving-refactor controls. Independent reference reads and XZ
decoding enforce the same 4 MiB physical/decoded and 64 MiB decoder-memory
bound before parsing expected values; invalid references yield unavailable,
zero-check observations, not codec regression credit. Both stored formats
reach the real legacy/schema-2 compact consumers and the inventory
generator/check through the public maintainer operation. Actual generator
controls use owned, clean Git source fixtures with empty maps, one supplied
glyph, or a representable same-count scalar replacement; they execute the
public generators and emitted-output consumer, not a
mock collector, and do not qualify upstream font provenance or font art.
The owned literal-provenance source
fixture gives the existing literal-provenance checker a local Git index of
its requested-root C/header inputs, without creating a commit or borrowing credentials.
The separate font-input fixture creates its own real local commit.
The execution-only closure follows transitive declared local imports from
the immutable candidate, including relative and function-local imports; an
unrelated new script does not become an origin prerequisite. Execution-only
data fixtures are staged from each observed immutable tree, so unrelated
fixture additions/deletions cannot change member identity or invent missing
origin inputs. The optional reviewed fixture adapter does not replace required
source capture; changed catalog/portrait validators remain semantic generated
inputs. Data fixtures are not promoted to semantic predicates, and missing
required origin imports still refuse explicitly. At admitted candidate calls,
value/type, arithmetic, attribute, lookup, runtime and LZMA failures are
contract violations, not unavailable setup evidence. The two candidate-call
paths share that finite error-family definition; independent reference and
OS/backend setup failures remain unavailable. Unrecognized failures never
supply success or affected-fixed credit and require explicit source triage.
For consumer programming-error controls, the test validates the complete
generated family before using a test-only admission patch to run the mapped
consumer alone. Unpatched production calls still reject incomplete generated,
wire and resource families. Complete positive and unavailable-negative runs
execute all generated roles; focused runs do not credit unexecuted siblings.
In production, only the complete generated CJK family stages its additional
fixtures, in its own existing worker root. Mixed requests retain their declared execution
union and observation order, but other probes cannot see CJK-only fixture
trees. Wire/resource-only observations read their declared indexes without
copying those fixture trees. The malformed-input decoder and CLI diagnostic
consumer reuse the same finite failure handling and preserve actual causes.
This binding does not wrap a whole-suite pass
as member evidence or replace the font CLI, candidate/master Build or final
delivery gates.

#### Default FEHRR migration variant

Issue [#349](https://github.com/laqieer/fireemblem8-expansion/issues/349)
uses the same case after the storage interface lands. From the exact clean
parent source root, run
`python3 -m scripts.fonttools.cjk repack-index --index fehrr --format packed`
and the existing
`python3 -m scripts.fonttools.cjk check`. Preserve original plain bytes in Git,
not in a second committed snapshot.

Compare the complete decoded before/after objects from the immutable parent
and candidate Git blobs using `decode_index`, including every source,
selection and glyph record. Compare all twelve bitmap/codepoint/width files
named by the four original manifest assets byte-for-byte; only the FEHRR index
and its physical checksum in the asset manifest change among generated files.
For committed verification, use a clean checkout of the exact #352 FEHRR
migration candidate recorded in its canonical evidence comment. Preserve any
existing work by using a separate checkout if necessary. Do not use current
`master` or a later descendant containing #350: that independently changes
runtime usage and its manifest fields, outside this comparison's scope.
With `BASE` set to the exact plain parent revision, run from that candidate's
source root:

```bash
python3 - "$BASE" <<'PY'
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from scripts.fonttools.cjk.resource_index import ENVELOPE_KIND, decode_index, encode_index

def at(revision, path):
    return subprocess.check_output(["git", "show", f"{revision}:{path}"])

def same(actual, expected, label):
    if actual != expected:
        raise SystemExit(label + " differs")

if not sys.argv[1].strip():
    raise SystemExit("BASE must identify the exact plain parent commit")
base = subprocess.check_output(
    ["git", "rev-parse", "--verify", "--end-of-options", sys.argv[1] + "^{commit}"],
    text=True,
).strip()
head = subprocess.check_output(["git", "rev-parse", "HEAD^{commit}"], text=True).strip()
if base == head:
    raise SystemExit("BASE must differ from the packed candidate")
subprocess.run(["git", "merge-base", "--is-ancestor", base, head], check=True)
index = "fonts/cjk/fehrr-sources.json"
manifest = "graphics/fonts/cjk/manifest.json"
stored = at("HEAD", index)
prior = at(base, index)
if json.loads(prior).get("kind") == ENVELOPE_KIND:
    raise SystemExit("BASE must contain the plain FEHRR index")
if json.loads(stored).get("kind") != ENVELOPE_KIND:
    raise SystemExit("HEAD must contain the packed FEHRR index")
same(encode_index(decode_index(prior)), encode_index(decode_index(stored)), "decoded index")
expected = json.loads(at(base, manifest))
for asset in expected["assets"].values():
    for kind in ("bitmap", "codepoints", "widths"):
        path = asset[kind]["path"]
        same(at(base, path), at("HEAD", path), path)
expected["sources"]["fehrr_priority"]["sha256"] = hashlib.sha256(stored).hexdigest()
same(encode_index(json.loads(at("HEAD", manifest))), encode_index(expected), manifest)
usage = "fonts/cjk/runtime_usage.json"
same(at(base, usage), at("HEAD", usage), usage)
print("complete decoded index, all twelve atlas files and checksum-only metadata match")
PY
```

This compares immutable committed candidates; before committing, inspect the
generated working-tree files with the same decoder and run the focused suite.
Run `python3 -B -m unittest scripts.fonttools.cjk.tests.test_resource_index.ResourceIndexTests.test_fehrr_fresh_plain_roots_produce_identical_packed_outputs -v`.
It creates two independent owned roots, explicitly converts each to plain
before fresh packed encoding with the same encoder build, and compares both
the stored index and physical asset manifest. Repeating packed on an already
packed input separately proves idempotence, not fresh-compression determinism.
Each owned root also pairs the packed index with its actual earlier plain
checksum, requires the real schema-2 default reader to reject without changing
the index/manifest/atlas files, restores the correct manifest and rechecks.
Run the focused resource-index suite from the now-packed starting state. Its stale-checksum
and malformed-input controls must still reject. No default runtime-usage,
font, atlas, locale or game-data conversion is part of this variant.

Report the complete generated-data deletion/replacement in review-size
evidence. The index is indivisible: partial JSON conversion is invalid. The
generated-line review exception does not exempt any blob from the existing
4 MiB old-plus-new raw gate or replace exact candidate/master delivery gates.

#### Default runtime-usage migration variant

Issue [#350](https://github.com/laqieer/fireemblem8-expansion/issues/350)
uses the same indexed case after the interface and FEHRR conversion. From
the exact clean parent, run
`python3 -m scripts.fonttools.cjk repack-index --index runtime-usage --format packed`,
the focused resource-index suite and `python3 -m scripts.fonttools.cjk check`.
Both packed starting representations must preserve complete logical data and
the requested representation through explicit format round trips. Only
unchanged packed inputs retain their original streams; fresh valid XZ bytes
can differ across encoder builds.
No classification, message, corpus, source-priority or atlas change is allowed.

The physical chain is usage bytes -> inventory output byte-count/hash ->
asset-manifest inventory checksum. The FEHRR index has no inventory-hash field
and remains byte-identical. To verify the committed conversion, run from
a clean checkout of the exact packed migration candidate (`HEAD`), with
`BASE` set to its pre-migration parent containing the plain usage index.
This is a conversion check, not a check of unrelated later usage changes:

```bash
python3 - "$BASE" <<'PY'
import hashlib
import json
import subprocess
import sys
from scripts.fonttools.cjk.resource_index import ENVELOPE_KIND, decode_index, encode_index

def at(revision, path):
    return subprocess.check_output(["git", "show", f"{revision}:{path}"])

def same(actual, expected, label):
    if actual != expected:
        raise SystemExit(label + " differs")

if not sys.argv[1].strip():
    raise SystemExit("BASE must identify the exact plain parent commit")
base = subprocess.check_output(
    ["git", "rev-parse", "--verify", "--end-of-options", sys.argv[1] + "^{commit}"],
    text=True,
).strip()
head = subprocess.check_output(["git", "rev-parse", "HEAD^{commit}"], text=True).strip()
if base == head:
    raise SystemExit("BASE must differ from the packed candidate")
subprocess.run(["git", "merge-base", "--is-ancestor", base, head], check=True)
usage = "fonts/cjk/runtime_usage.json"
inventory = "fonts/cjk/inventory.json"
manifest = "graphics/fonts/cjk/manifest.json"
stored = at("HEAD", usage)
prior = at(base, usage)
if json.loads(prior).get("kind") == ENVELOPE_KIND:
    raise SystemExit("BASE must contain the plain runtime-usage index")
if json.loads(stored).get("kind") != ENVELOPE_KIND:
    raise SystemExit("HEAD must contain the packed runtime-usage index")
same(encode_index(decode_index(prior)), encode_index(decode_index(stored)), "decoded usage")
expected = json.loads(at(base, inventory))
expected["outputs"][usage] = {
    "byte_count": len(stored), "sha256": hashlib.sha256(stored).hexdigest(),
}
same(encode_index(json.loads(at("HEAD", inventory))), encode_index(expected), inventory)
expected = json.loads(at(base, manifest))
for asset in expected["assets"].values():
    for kind in ("bitmap", "codepoints", "widths"):
        path = asset[kind]["path"]
        same(at(base, path), at("HEAD", path), path)
expected["sources"]["inventory"]["sha256"] = hashlib.sha256(at("HEAD", inventory)).hexdigest()
same(encode_index(json.loads(at("HEAD", manifest))), encode_index(expected), manifest)
fehrr = "fonts/cjk/fehrr-sources.json"
same(at(base, fehrr), at("HEAD", fehrr), fehrr)
print("all usage records/policies, twelve atlas files and checksum-only metadata match")
PY
```

Run `python3 -B -m unittest scripts.fonttools.cjk.tests.test_resource_index.ResourceIndexTests.test_actual_cli_round_trips_both_indexes_with_existing_consumers -v`.
Its owned complete source/font fixture captures an actual plain usage output
record, packs the input, reinserts that stale byte-count/hash and updates the
manifest's inventory checksum. Compact-asset validation must still succeed,
but the real runtime-usage CLI must reject without changing any named output.
Restoring current metadata must succeed. Before packing, it also copies the
plain state to a second independent owned root; both actual CLI fresh encodes
must produce identical usage, inventory and manifest bytes with the same
encoder build. Repeating packed on an already-packed input separately proves
idempotence, not fresh-compression determinism.
Existing corrupt/truncated/trailing/bounded-input controls remain mandatory.
This is another indivisible generated-index conversion: report every deleted
line and alternative complete-data proof, retain the unchanged 4 MiB raw
boundary and all parent-first candidate/master completion gates. No manual
judgment, font art or production-game qualification is supplied.

### TC-CJK-INDEX-COST-001: CJK index regeneration cost

For issue [#459](https://github.com/laqieer/fireemblem8-expansion/issues/459),
start from a clean source checkout with Python 3 and the committed CJK inputs.
No optional profile, ROM, emulator or manual judgment is required.

1. Run `python3 -B -m unittest scripts.fonttools.cjk.tests.test_resource_index.ResourceIndexTests.test_actual_cli_round_trips_both_indexes_with_existing_consumers -v`.
   Both FEHRR representations and both runtime-usage representations must
   round-trip; the first FEHRR state is checked directly and the final one is
   checked by the next runtime-usage CLI precheck. Fresh-root output and
   compact assets must match.
2. The owned fixture must reject a stale inventory through the CLI without
   writing any named output, even when the manifest checksum matches the stale
   inventory. It must also reject the broken FEHRR index without writes.
   Restored valid metadata must remain valid.
3. In a disposable source copy, change `#include "global.h"` in
   `src/uiarena.c` to `#include    "global.h"` and rerun the same test. The
   semantically equivalent formatting must pass; discard the copy afterward.

The test owns and removes its temporary roots. This host-only case does not
change game data, saves, locale content, configuration, ROM/RAM or archival
behavior, and does not qualify rendered fonts or game behavior.

## Inventory contract

Run:

```bash
make -f cjk_fonts.mk cjk-fonts-generate-inventory
make -f cjk_fonts.mk cjk-fonts-check
```

(Or invoke the CLI directly with `--compile-context build/expansion-modern-locale-en-ja-zh-hans/release/aapcs/selected-text-inputs.json` after `make -f cjk_fonts.mk cjk-fonts-prepare-observations`.)

If catalog/source provenance changes but the regenerated CJK corpora remain
byte-identical to the committed FEBuilder oracle, refresh only the compact
asset inventory hash with:

```bash
python3 -m scripts.fonttools.cjk refresh-provenance
```

This command first verifies the current manifest, corpora, and immutable
generation report. It does not permit changed glyph rows or raster payloads
to inherit stale FEBuilder evidence.

Direct talk-consumer files are traversed in canonical path order. If multiple
files name the same message, the existing last-consumer explanation therefore
has a stable owner regardless of filesystem enumeration order; all unique
message IDs remain covered.

### TC-CJK-INVENTORY-ORDER-001: deterministic consumer inventory

Issue [#272](https://github.com/laqieer/fireemblem8-expansion/issues/272) fixes
host inventory reproducibility, with no font, glyph, locale text, ROM/RAM,
save, configuration or archival change. Start from a clean checkout with
Python 3. No optional profile, emulator, ROM or manual judgment is required.

1. Run `python3 -m unittest scripts.fonttools.cjk.tests.test_cjk_fonts.CjkFontTests.test_direct_talk_inventory_is_independent_of_directory_order`.
   The fixture creates real C source files with overlapping and unique
   message consumers, reverses their enumeration, and requires identical
   classification/reasons with every unique target retained. Removing the
   canonical traversal produces two different explanations for message 15.
2. Run `python3 -m unittest scripts.fonttools.cjk.tests.test_cjk_fonts.CjkFontTests.test_inventory_regeneration_is_byte_identical`.
   This generates every inventory output under both forward and reverse
   source enumeration, compares the output bytes between orders, and checks
   both against committed metadata. Run `make -f cjk_fonts.mk cjk-fonts-check`
   for the existing combined inventory/provenance boundary.
3. When intentionally refreshing consumer metadata, use
   `make -f cjk_fonts.mk cjk-fonts-refresh-provenance` and inspect the diff.
   Explanations and their dependent inventory checksums may change, but
   corpora, glyph counts, raster payloads and widths must not. The existing
   provenance-refresh regression rejects a changed font oracle.

Packed storage makes the raw Git diff intentionally opaque. To inspect actual
changed `reason`/`styles` records after a refresh, set `BASE` to `HEAD` or an
exact pre-refresh commit and compare its decoded index with the working tree:
Each record is displayed on one line with its locale and ID, so any changed
field remains identifiable without depending on diff context or JSON key order.
Root and locale metadata are displayed separately without omitting fields.

```bash
python3 - "$BASE" <<'PY'
import difflib
import json
import subprocess
import sys
from pathlib import Path
from scripts.fonttools.cjk.resource_index import decode_index

if not sys.argv[1].strip():
    raise SystemExit("BASE must identify the pre-refresh commit")
base = subprocess.check_output(
    ["git", "rev-parse", "--verify", "--end-of-options", sys.argv[1] + "^{commit}"],
    text=True,
).strip()
path = "fonts/cjk/runtime_usage.json"
before = decode_index(subprocess.check_output(["git", "show", f"{base}:{path}"]))
after = decode_index(Path(path).read_bytes())
def lines(value):
    rows = [{key: item for key, item in value.items() if key != "locales"}]
    for locale, usage in sorted(value["locales"].items()):
        rows.append({
            "locale": locale,
            "metadata": {key: item for key, item in usage.items() if key != "records"},
        })
        rows.extend({"locale": locale, "record": record} for record in usage["records"])
    return [json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows]
sys.stdout.writelines(difflib.unified_diff(
    lines(before), lines(after), fromfile=f"{base}:{path}", tofile=f"working-tree:{path}",
))
PY
```

The temporary fixture cleans its own files; generation only writes the
existing named inventory outputs. Dependencies are the existing CJK
inventory/provenance interfaces; no new dependency or feature conflict is
introduced. This procedure does not claim native Make evaluator qualification.

The inventory reads the committed normalized sources:

- `texts/locales/ja/indexed.txt`;
- materialized providers in `texts/locales/ja/raw.json`;
- `texts/locales/zh-Hans/indexed.txt`;
- unique records in `texts/locales/zh-Hans/raw.json`;
- canonical 329-string full-game authored catalogs under
  `texts/locales/authored/`, whose manifest pins the source queue and every
  reviewed shard;
- active `texts/expansion` catalog strings, resolved through the English
  catalog only for defensive sparse-profile behavior; the committed JA/ZH
  catalogs contain all 61 active keys and contribute zero fallback strings.

Bracketed game controls (named or `[CTRL:HHHH]`) and `{N}` expansion
placeholders are not glyphs.
Visible text is normalized with NFC only. ASCII remains in the existing
runtime fonts. The source contains one non-ASCII spacing scalar, U+3000
IDEOGRAPHIC SPACE; FEBuilder schema v1 rejects whitespace, so U+3000 is
reported separately and the runtime gives it an explicit advance rather than
performing a bitmap lookup. Verified FE8J indexed/raw providers preserve the
original SJIS `0x8140` token and its 6-pixel advance; authored Unicode U+3000
remains a distinct 16-pixel ideographic space.

Current deterministic counts:

| Locale | Source non-ASCII | System glyphs | Talk glyphs |
| --- | ---: | ---: | --- |
| `ja` | 1,786 | 1,174 | 1,731 |
| `zh-Hans` | 2,442 | 1,459 | 2,382 |
| union | 3,256 | 3,255 | U+3000 is the one spacing scalar |

The sorted corpora are in `fonts/cjk/corpora/`; human-readable scalar maps are
in `fonts/cjk/maps/`; counts, input hashes, output hashes, token rules, and
contributions are in `fonts/cjk/inventory.json`.

The same source corpora feed the full-game line-break contract. Before catalog
compression, `python3 -m scripts.localization.game_catalog check-width`
measures localized payloads with these committed per-style width tables and
inserts only safe runtime `[NL]` controls in generated output. It never adds a
glyph, so a successful width check also proves every rendered scalar was in
the atlas corpus; `make -f cjk_fonts.mk cjk-fonts-check cjk-fonts-test`
remains the independent atlas/provenance gate.

## FEHRR source-priority import

The committed source lock `fonts/cjk/fehrr-sources.json` records the exact
clean FEHRR commit, every selected original-game PNG hash, its packed 2bpp
hash, and its source-game width. It covers the current corpora as follows:

| Runtime asset | FEHRR source | Original glyphs | FEBuilder fallback |
| --- | --- | ---: | ---: |
| `ja.system` | `fe8j` item, then text | 1,098 same-style + 73 cross-style + 3 supplemental | 0 |
| `ja.talk` | `fe8j` text, then item | 1,729 same-style + 2 cross-style | 0 |
| `zh-Hans.system` | `fe8cn` item, then text | 1,317 same-style + 106 cross-style + 36 supplemental | 0 |
| `zh-Hans.talk` | `fe8cn` text, then item | 2,354 same-style + 27 supplemental | 1 (`％`, absent from configured tiers) |

The corpora are derived from checked runtime usage, not copied wholesale:
system has 1,174 JA / 1,459 ZH glyphs; talk has 1,731 JA / 2,382 ZH glyphs.
Descriptions are deliberately in both styles. The lock records every runtime
string's system/talk/both classification and rejects an unclassified string or
accidental corpus re-union. FEHRR priority is same-game same-style, then
same-game cross-style, then the pinned FEHRR punctuation/common-language/
missing-glyph tiers, then the verified full-union FEBuilder baseline. A selected
same-game PNG that is completely blank is treated as unavailable and follows
the same-game cross-style fallback path; this keeps blank source art from
entering the runtime font. Thus a fallback count is never described as an FEBuilder
export omission or as proof that an original-game glyph is absent. The one
remaining fallback is U+FF05 FULLWIDTH PERCENT in the Simplified-Chinese talk
font because it is absent from all configured style tiers. FE8J has one
duplicate text declaration for U+30FB; the first declaration (7 px) remains
the selected source-map width, while its blank text PNG uses the visible item
glyph and the ignored 1 px declaration is recorded in the lock.

To refresh source-priority assets, use a clean checkout with the canonical
`https://github.com/laqieer/FEHRR.git` `origin`:

```bash
make -f cjk_fonts.mk cjk-fonts-import-fehrr FEHRR_ROOT=../FEHRR
```

After a runtime usage/classification change, regenerate the split assets with:

```bash
make -f cjk_fonts.mk cjk-fonts-split-runtime FEHRR_ROOT=../FEHRR
```

The command reads only `glyph/fe8j` and `glyph/fe8cn`, converts their indexed
16×16 PNG palette indices directly to the runtime 2bpp format, updates the
four aggregate glyph and width files, and rewrites the source lock and compact
manifest. It rejects a dirty/wrong repository, malformed maps or PNGs, source
coverage changes without a fresh fallback baseline, and non-deterministic
output. Do not hand-edit the lock or aggregate outputs.

When intentionally updating to an FEHRR revision whose coverage changes,
first regenerate the FEBuilder baseline through the maintainer sequence below,
then apply this import. This guarantees newly missing scalars return to the
FEBuilderGBA output rather than an obsolete FEHRR glyph.

## Licensed FEBuilder fallback inputs

The repository vendors unmodified, region-appropriate Noto CJK 2.004 Regular
SubsetOTF files from upstream commit
`f8d157532fbfaeda587e826d4cd5b21a49186f7c`:

| Locale | File | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| `ja` | `NotoSansJP-Regular.otf` | 4,533,028 | `dff723ba59d57d136764a04b9b2d03205544f7cd785a711442d6d2d085ac5073` |
| `zh-Hans` | `NotoSansSC-Regular.otf` | 8,331,336 | `faa6c9df652116dde789d351359f3d7e5d2285a2b2a1f04a2d7244df706d5ea9` |

Both are licensed under OFL-1.1. The exact upstream license is vendored as
`fonts/cjk/licenses/Noto-CJK-OFL-1.1.txt` with SHA-256
`6a73f9541c2de74158c0e7cf6b0a58ef774f5a780bf191f2d7ec9cc53efe2bf2`.
See `fonts/cjk/font-sources.json` and
`fonts/cjk/THIRD_PARTY_NOTICES.md`.

The generator/source-font quality follow-up is tracked upstream at
[FEBuilderGBA #2092](https://github.com/laqieer/FEBuilderGBA/issues/2092).

Normal work is offline. If a vendored input must be restored, the explicit
network bootstrap uses immutable URLs and refuses a hash mismatch:

```bash
python3 -m scripts.fonttools.cjk bootstrap-fonts
```

## FEBuilderGBA maintainer gate

`fonts/cjk/febuilder-manifest.json` is strict schema v1 with four
`main-16x16` jobs:

- `ja-system`: item style, 12 px;
- `ja-talk`: text style, 11 px;
- `zh-hans-system`: item style, 12 px;
- `zh-hans-talk`: text style, 11 px.

Each job uses the complete locale bitmap corpus and a deterministic dense
temporary `moji` mapping. Runtime lookup does not use that mapping; it uses the
generated Unicode tables described below. This is the fallback baseline, not
the final priority order.

Build FEBuilderGBA CLI issue #2034 from a trusted checkout, then set
`FEBUILDER_CLI`. For a framework-dependent build this may contain both the
`dotnet` executable and CLI DLL:

```bash
make -f cjk_fonts.mk cjk-fonts-febuilder-all \
  FEBUILDER_CLI="/path/to/dotnet /path/to/FEBuilderGBA.CLI.dll"
```

The explicit maintainer sequence is:

1. dry-run provenance and capacity planning;
2. generate the manifest jobs and their derived corpus row count;
3. validate with the immutable external generation report;
4. non-rasterizing byte-for-byte roundtrip;
5. record the generation report and gate evidence after all commands exit zero;
6. create a deterministic temporary archive under `build/tmp/cjk-fonts/`,
   import it twice to prove deterministic compact output;
7. apply the clean, pinned FEHRR source-priority import; and
8. check the hybrid assets.

The committed run used FEBuilderGBA commit
`c1700532b27c579511585ca63e2d63222b9ea646` and .NET SDK 10.0.302.
Machine-readable evidence is in
`fonts/cjk/reports/febuilder-gates.json`; the full immutable oracle is
`fonts/cjk/reports/febuilder-generation-report.json`. FEBuilder package
directories and archives are temporary maintainer artifacts under
`build/tmp/cjk-fonts/`; neither loose PNG package trees nor ZIP archives are
committed. Delete that ignored directory at any time and rerun the command
above to reproduce the gate.

`cjk-fonts-febuilder-all` performs steps 1–8 in order and therefore requires
both `FEBUILDER_CLI` and a clean `FEHRR_ROOT` checkout. Running
`cjk-fonts-import` by itself creates only the temporary FEBuilder baseline; do
not commit that intermediate state.

## Sprint 3 aggregate asset contract

For each `locale.style`, `graphics/fonts/cjk/` contains:

- `*.codepoints.u32le`: sorted unique little-endian `uint32` Unicode scalars;
- `*.widths.u8`: one unsigned width byte per scalar, range 1 through 16;
- `*.glyphs.2bpp`: one 64-byte 16x16 bitmap per scalar, row-major, four
  low-bit-first 2bpp pixels per byte.

Binary-search the codepoint table. The matching index selects one width byte
and one fixed-stride bitmap. `graphics/fonts/cjk/manifest.json` pins every
asset hash and all package/report provenance.

The four locale/style payloads total **594,090 bytes**, or **594,096 bytes**
when every blob is independently aligned to four bytes. This budget includes
the bitmap, width, and Unicode index data, but not future linker/table
wrappers.

## Verification

Normal stdlib-only verification:

```bash
make -f cjk_fonts.mk cjk-fonts-check cjk-fonts-test
```

These checks regenerate the inventory, derive expected job/row counts from the
manifest and corpora, verify the recorded FEBuilder gates and report hashes,
require nonzero 64-byte glyphs, validate widths and exact catalog/game scalar
coverage, compare every aggregate hash, and reject ZIP files or ZIP magic in
the committed font domain. They also verify every FEHRR-selected packed glyph
and original width against the pinned source lock, and verify every scalar
absent from FEHRR is byte-for-byte the recorded FEBuilder fallback. They do
not invoke FEHRR, FEBuilderGBA, or download anything. The explicit maintainer
gate above performs the temporary package generation, validation, roundtrip,
and source-priority import.

These are parsed/binary artifact contracts, not source-spelling checks:
renaming an implementation helper does not affect them, while a missing,
reordered, malformed, or width-incompatible glyph changes the generated
inventory or decoded asset and fails validation.
