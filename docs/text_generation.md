# Text generation and atomic publication

The shared text producer is `scripts/texttools/textprocess.py`. Modern and
archival builds use its existing message-ID and Huffman formats; this is
separate from authoring expansion localization catalogs.

```bash
python3 scripts/texttools/textprocess.py texts/texts.txt texts/textdefs.txt \
  src/msg_data.c include/constants/msg.h utf8
```

The CLI arguments remain text source, control definitions, C output, header
output, and encoding (`utf8` or `cp932`). Input includes remain relative to the
input file. An absolute script path also works from another working directory,
including paths with spaces; the sibling `huffman` import does not require
installing another package.

For native UTF-8 output, an unpaired final literal before `[X]` is emitted
separately from the zero terminator. The native Huffman decoder omits a zero
high byte, so combining them would decode beyond the authored message.
`TC-TEXT-NATIVE-TERMINATOR-001` in the
[core framework cases](test-cases/core-framework.md#tc-text-native-terminator-001-preserve-native-huffman-terminators)
exercises the generated stream and the ARM consumer. General control and
selected-source admission remain separate; this fix adds no project flag.

## Publication contract

[Issue #268](https://github.com/laqieer/fireemblem8-expansion/issues/268) fixes
readers observing shared files while the generator was still writing them.
Separate object-build roots do not isolate the shared `src/msg_data.c` recipe
and `include/constants/msg.h`. The previous producer opened final names with
`w`, so a real compiler could encounter a naturally buffered partial header
with an unterminated `#ifndef`.

Each output is streamed into a unique, exclusively created staging file in
the destination directory. Both renderers and closes must finish before any
publication. Each changed file is then atomically replaced; complete existing
files remain available while staging is in progress. Byte-identical output
keeps the existing inode and modification time. Existing permission bits are
preserved; new files use ordinary `0666` creation subject to the caller's
umask. Existing output symlinks are resolved to their targets before staging.
Only the invocation's own staged paths are cleaned, and failures propagate.
The publication fix itself did not change the parser, message IDs, Huffman
table, encoding or generated-byte format.

This is **per-file atomicity**, not a multi-file transaction. A replace failure
after the header was committed can leave a complete new header and complete
old C file. The producer never rolls back another writer's committed file.
Same-input concurrent producers are supported; different configurations that
intentionally share output names do not gain pair-level version isolation.
Publication may replace inodes and does not claim crash durability,
preservation of arbitrary external ACL/ownership metadata, or protection from
concurrent retargeting of filesystem links.

The regression suite has one explicit `extended-host-tests` owner next to the
texttools codec suite:

```bash
python3 -m unittest scripts.texttools.tests.test_textprocess_publication -v
```

It is not hidden in the `test_multilang_codec*.py` pattern and does not
rediscover unrelated text suites. The upstream mirror retains every prior
gate and this gate. Issue #390 later splits three other host groups into
independent workers; this gate remains in `extended-host-tests`.

## Native message transformations

Modern English/qps message transformations iterate FE controls rather than
treating every zero byte as the end of a C string. Face IDs and color-control
arguments may contain zero; substitutions and article insertion retain the
bytes after them in both the text and its prefix. Character-name controls
read all four saved character slots through their declared fields. The
4 KiB native message buffer and its existing scratch regions are unchanged.
A transformation that exceeds its known scratch or output region returns
`<!LOC_OVF!>`; a bounded malformed stream returns `<!LOC_BAD!>`.

English/qps uses the native single-byte glyph grammar. Localized profiles use
UTF-8 scalars and normalize imported English glyphs before rendering. These
grammars cannot be inferred from bytes alone: `e9 93 80 20` is two native
glyphs followed by `[Tact]`, but a UTF-8 scalar followed by a space in a
localized stream. The build profile selects the existing grammar; arbitrary
UTF-8 rendering in the native profile is not implied. The archival path is
unchanged.

The legacy `InsertPrefix` interface has no capacity argument for arbitrary
caller-owned buffers; callers must still supply enough space. Likewise, this
change does not bound the native Huffman decoder or nested message lookup.
Selected-source and transformed-storage admission are tracked by #374, and
renderer/resource qualification by #375.

The exact native and localized regression procedure is
[`TC-TEXT-NATIVE-TRANSFORM-001`](test-cases/core-framework.md#tc-text-native-transform-001-preserve-native-control-operands-and-substitutions).

## TC-TEXT-ATOMIC-PUBLICATION-001: Publish complete shared text outputs

- **Issue/configuration:** #268; ordinary host text generation for modern and
  archival inputs, without a ROM or ARM runtime.
- **Prerequisites:** Python 3 and a host `cc` compiler/preprocessor. Use an
  owned temporary directory with synthetic text/control inputs, a minimal
  `global.h` defining `u8`/`u32`, and complete prior header/C outputs.
- **Starting state:** do not inject faults into live project outputs. The
  suite creates and removes its own fixture files and producer processes.

1. Run the exact regression command above. At the original renderer's natural
   buffered-write boundaries, read both final paths and run the real header
   preprocessor and C syntax reader. Require complete old output during
   staging and complete old-or-new bytes around every replacement.
2. Use two actual producer processes with identical inputs and shared final
   names. IPC barriers must force both into header and C buffered writes
   concurrently; do not rely on sleeps or a lucky scheduling loop. Require
   distinct same-directory staged names, successful producers, serial-reference
   bytes and no remaining owned staging. Names are recorded at real staging
   opens, not recovered from Linux procfs; the test runs with procfs lookup
   unavailable.
3. Check UTF-8/CP932 serial byte equivalence, unchanged regeneration,
   permissions/umask, output symlinks, spaces, and the actual standalone CLI
   from another directory. Compile the small generated C fixture to an object.
4. Inject parsing, rendering, staging, writing, closing and replacement errors.
   Pre-publication failures retain both prior outputs. A later replacement
   failure preserves complete already-published or competing-writer outputs;
   no cross-file rollback is expected. Cleanup failures are explicit and never
   justify deleting another invocation's staging.
5. The same regression command also runs a deliberately direct-to-final
   buffered writer using the current serial renderers. Its ordinary buffered
   line writes must expose partial header/C bytes and real compiler-reader
   failures. The C reader uses the public message/Huffman globals, rejecting
   a valid prefix that omits those definitions. Complete final files must
   then parse and match the serial bytes.
   Compiler status, incomplete byte count and final restoration establish
   the negative result; GCC-specific diagnostic wording is not required.
   This automates the old publication behavior without committing an old
   source snapshot or depending on the renderers' write-call grouping.
   The exact preimage producer may also be run in a disposable copy; its
   recorded failures remain distinct from the fixed publisher's positives.

**Expected result:** all readers see complete per-file versions; generated
bytes and IDs match the serial reference, and both concurrent same-input
producers succeed. The former direct-to-final writer is the negative control.

**Dependencies/conflicts:** existing text parsing/Huffman/Make interfaces and
host compiler only. There is no gameplay, save, ABI, locale catalog, item-cap
or profile-identity change and no new feature flag. Independent ownership work
in #180 consumes the fix after integration; it is not part of this change.
No manual criterion or broad ROM/archival build is required. Roll back by a
normal fix-forward/revert rather than serializing builds or skipping this gate.
