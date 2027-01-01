# Story Auto-Play (issue #710)

`EXPANSION_STORY_AUTOPLAY` is a permanent, default-enabled (`1` on modern
AAPCS builds, `0` on the archival agbcc lane) core framework capability that
adds a localized **Story Auto-Play** option to the in-game Options / Config
menu and a live in-dialogue **`L`** toggle hotkey.

In-game Story Auto-Play defaults to **`OFF`** (`0`), so vanilla dialogue pause
behavior at every `[A]` input prompt (`TalkWaitForInput_OnIdle` in
`src/scene.c`) is completely unchanged until the player opts in.

## Build configuration & change gate

| Interface | Values | Default | Effect |
| --- | --- | --- | --- |
| Autoconf | `--enable-story-autoplay` / `--disable-story-autoplay` | enabled (`1`) | Persist `EXPANSION_STORY_AUTOPLAY` in `config.autotools.mk`. |
| Make (`config.mk`) | `EXPANSION_STORY_AUTOPLAY=0\|1` | `1` | Enable or compile out the Config row, `L` hotkey, visual indicator, and auto-advance timer. |
| C macro (`include/expansion_config.h`) | `FE8_EXPANSION_STORY_AUTOPLAY` | `1` (modern) / `0` (archival) | Compile-time gate enforced with strict binary validation. |

- Setting `EXPANSION_STORY_AUTOPLAY=0` (`--disable-story-autoplay`) compiles
  out the 15th Config menu row (`GAME_OPTION_STORY_AUTOPLAY`), hotkey, visual
  indicator, and auto-advance logic, and folds `story_autoplay: 0` into
  `config_fingerprint`.
- The archival agbcc lane (`make legacy`) keeps `FE8_EXPANSION_STORY_AUTOPLAY=0`
  and rejects an explicit `EXPANSION_STORY_AUTOPLAY=1` before compilation.

## In-game Options / Config row

- Appended as `GAME_OPTION_STORY_AUTOPLAY = 18` at row `14` of
  `gGameOptionsUiOrder` (immediately after `GAME_OPTION_LANGUAGE` at row `13`),
  leaving `struct Selector` and `struct GameOption` ABIs unchanged.
- Dedicated 16×16 medallion icon at `.icon = 0x24` in
  `graphics/misc/Img_ConfigUiIcons.png` (`Img_ConfigUiIcons.legacy.png` is
  untouched for the archival lane).
- Localized expansion-catalog label (`story_autoplay.settings_label`, ID `175`)
  and help text (`story_autoplay.settings_help`, ID `176`) across all 7
  authored locales (`en`, `ja`, `zh-Hans`, `fr`, `de`, `es`, `it`), reusing
  localized vanilla selector strings `MSG_0BE` (`OFF`), `MSG_0C3` (`Slow`),
  `MSG_0C4` (`Norm`), and `MSG_0C5` (`Fast`).

## Timing semantics & live `L` toggle

Because GBA Fire Emblem has no dialogue voice clips, Story Auto-Play advances
`TalkWaitForInput_OnIdle` after a deterministic reading delay at 60 fps (in
addition to `gProcScr_TalkWaitForInput`'s built-in 8-frame `PROC_SLEEP(8)`):

| Stored value | Mode | Delay after `PROC_SLEEP(8)` | Indicator chevrons |
| --- | --- | --- | --- |
| `0` | `OFF` (default) | Manual wait (never auto-advances) | Hidden |
| `1` | `Slow` | `135` frames (~2.25 s) | 1 pulsing pip (`>`) |
| `2` | `Norm` | `75` frames (~1.25 s) | 2 pulsing pips (`>>`) |
| `3` | `Fast` | `30` frames (~0.50 s) | 3 pulsing pips (`>>>`) |

- **Live toggle (`L` button):** Pressing bare `L` during eligible story
  dialogue (`Talk`, `CgText`, `BoxDialogue`, and World Map `StartWmTextMsg`)
  toggles between `OFF` and the player's last active pace (defaulting to
  `Norm`), persists immediately into `gPlaySt.config.storyAutoPlay`, plays
  `SONG_SE_SYS_WINDOW_SELECT1` (ON) or `SONG_SE_SYS_WINDOW_CANSEL1` (OFF), and
  guards against chord modifiers (`R | SELECT | START`) and same-frame
  sibling/child double-toggles.
- **Visual feedback:** While active during story dialogue with `LoadObjUIGfx()`
  loaded (non-sprite, non-battle-animation talk), renders 1–3 pulsing pips in
  the top-right safe area (`y = 4`) using existing `gGfx_MiscUiGraphics` tiles
  `0x08`/`0x09` with zero extra OBJ VRAM allocation.
- **Safety boundaries:**
  - Immediate manual advance (`A`, `B`, `DPAD`) and cutscene skip (`B`,
    `START`) remain unchanged at all times.
  - Yes/No, Buy/Sell, and Ask/Exit choice prompts (`TalkChoice_OnIdle`,
    `YesNoChoice_OnIdle`) **never** auto-confirm or auto-cancel.
  - Shop (`gProcScr_Shop`), Arena (`gProcScr_ArenaUiMain`,
    `gProcScr_ArenaUiResults`), and Link Arena (`BM_FLAG_LINKARENA`) contexts
    are explicitly excluded.

## Persistence, dependencies, and conflicts

- **Persistence:** Stored in `gPlaySt.config.storyAutoPlay` (2 bits carved from
  previously unused `unk43_4:5` -> `storyAutoPlay:2` + `unk43_4:3` under
  `#ifndef FE8_ARCHIVAL_BUILD`). `sizeof(struct PlaySt_OptionBits)` remains
  `0x8`, `sizeof(struct PlaySt)` remains `0x4C`, all existing field offsets are
  unchanged, and `EXPANSION_SAVE_COMPAT_EPOCH` is unchanged (`2` default,
  `256` Restoration of Grado). Existing saves default cleanly to `0` (`OFF`).
- **Dependencies:** Modern AAPCS build (`FE8_EXPANSION_MODERN_BUILD=1`) and the
  expansion localization catalog (`texts/expansion/registry.json`).
- **Conflicts:** None with any starter feature, localization profile, flashcart
  profile, debug tools, or hotkey (`L` ignores `R | SELECT | START` chords).

## Public API & validation

Public C interface: `include/expansion_story_autoplay.h` /
`src/expansion_story_autoplay.c`.

Tester-facing procedure:
[`TC-UI-STORY-AUTOPLAY-001`](test-cases/story-autoplay.md#tc-ui-story-autoplay-001-configure-and-live-toggle-story-auto-play-across-story-dialogue-while-preserving-default-off-pause).
