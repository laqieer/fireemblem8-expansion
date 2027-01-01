# Restoration of Grado — Typed Narrative Bindings (`#316`)

This directory owns the project-level typed narrative text bindings and
representative CH00/CH02 trilingual drafts for **Restoration of Grado**
(issue `#316`). It keeps all campaign text strictly under
`examples/restoration-of-grado/text/` and compiles through the existing
`scripts/texttools/textprocess.py` and `scripts.localization.game_catalog`
toolchain without duplicating encoders, Huffman tables, or runtime decoders,
and without mutating tracked `include/constants/msg.h` or default ROM builds.

## Authoritative files

- `bindings.json` — single authoritative typed registry (`schema_version: 1`,
  `target_count: 132`: retained empty sentinel `0x0000` / `MSG_000` plus 131
  CH00/CH02 scene, branch, choice, speakerless narration/system, and short-UI segments). Declares:
  - retained slot `0x0000` (`MSG_000`);
  - reserved namespaces (`SCN-`, `CHOICE-`, `UI-`, `SUP-`, `END-`) so later
    support (`#322`/`#323`) and ending (`#324`) expansions never collide;
  - immutable `retired_identities` that cannot be reused;
  - typed speaker bindings validated against `texts/textdefs.txt` and
    `assets/portrait_registry.json` (`shipped-alias` for Amelia/Duessel/Natasha/Knoll,
    explicit `provisional-standin` for original characters pending `#325`);
  - typed branch/choice conditions validated against
    `examples/restoration-of-grado/include/grado_campaign_state.def` and
    `grado_state.h`;
  - `short_ui_resources` explicitly declaring `graphic_carrier: false`,
    keeping short text surfaces separate from graphic title/BG/portrait assets.
- `catalog.en.json`, `catalog.ja.json`, `catalog.zh-Hans.json` — 1:1 keyed
  trilingual catalogs in real FE8 control syntax (`[OpenMidLeft]`,
  `[LoadFace][FID_*]`, `[NL]`, `[NL2]`, `[A]`, `[....]`, `[BreakTalk]`, `[X]`).
  Locale-specific page breaks (`[A]`/`[NL2]`) vary naturally across languages
  while `[BreakTalk]` continuation counts match `segment.continuations`
  identically across all three locales.
- `adapter.py` — fail-closed validator and build-local emitter producing
  `grado_texts.txt`, `grado_msg_aliases.h`, `grado_mapping.json`,
  `grado_authored_{ja,zh_hans}.json`, `grado_aliases.json`, and
  `grado_consumers.c` into any caller-owned temporary/build directory
  (reusing the canonical shared `texts/locales/mapping/text_width_contexts.json`
for `#375` renderer width policy), including single-slot `FaceConfig_FightEvent`
(`[ClearFace]` before switching speakers), `144px` (`18`-tile) in-battle
`PutTalkBubble` `Win0` line-width bounds across `en`/`ja`/`zh-Hans`, closed
in-battle control opcodes (rejecting map-only `0x12..0x15` bubble-resize/close,
`0x18..0x1B` choices, and `[Move*]`), and `banim` combatant side
(`[OpenMidLeft]` for `EKR_POS_L` enemies and ally defeat responders,
`[OpenMidRight]` for `EKR_POS_R` player/ally combatants) enforcement across all
`gBattleTalkList` and `gDefeatTalkList` segments (including transitive
`EventScr_*` sub-scripts), plus narrative-hygiene validation (`#712` /
`TC-GRADO-TEXT-POLISH-001`: rejecting leaked screenplay speaker prefixes in
`talk_dialogue_240` bubbles, unquoted first-person POV breaks in third-person
`END-SOLO-*`/`END-PAIR-*` chronicle cards, anachronistic modern/software
jargon, and Japanese protagonist `一人称` drift).

## Boundaries and non-goals

- **LQA boundary (`draft-unreviewed`):** These CH00/CH02 trilingual catalogs
  are mechanically validated against FE8 control, portrait, continuation,
  width, and storage contracts; human target-language `TEST-I18N-LQA` prose
  acceptance remains an explicit downstream hold on the Design content PRs.
- **Font boundary (`#326`):** Measured against the stock FE8U split CJK
  runtime atlases (`graphics/fonts/cjk/`) under `#375`'s renderer style
  requirements (`character_name_40`/`system_default_240` -> `system`,
  `talk_dialogue_240` -> `talk`, `box_dialogue_192` -> `system` + `talk`),
  Grado CH00/CH02 requires **37 unique missing JA codepoints** (27 `system`,
  22 `talk`, e.g. `U+846C` `葬`) and **49 unique missing ZH-Hans codepoints**
  (34 `system`, 27 `talk`). `test_grado_narrative_bindings.py` explicitly
  verifies that compiling against the unmodified stock CJK atlas fails loudly
  on missing glyphs, keeping project CJK font generation owned by `#326`.

## Commands

```bash
# Validate bindings.json and en/ja/zh-Hans catalogs
python3 examples/restoration-of-grado/text/adapter.py validate

# Run full TC-GRADO-NARRATIVE-001 positive + negative suite (real textprocess.py,
# ARM GCC admission #374, renderer qualification #375, and stock-atlas control)
python3 -B -m unittest scripts.localization.game_catalog.tests.test_grado_narrative_bindings -v
```
