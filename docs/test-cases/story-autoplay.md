# Story Auto-Play feature cases

These procedures cover the permanent, default-enabled `EXPANSION_STORY_AUTOPLAY`
framework capability introduced by issue
[#710](https://github.com/laqieer/fireemblem8-expansion/issues/710) and
documented in [`docs/story_autoplay.md`](../story_autoplay.md) and
[`docs/config_identity.md`](../config_identity.md).

## TC-UI-STORY-AUTOPLAY-001: Configure and live-toggle Story Auto-Play across story dialogue while preserving default-OFF pause

- **Feature / originating issue:** `story-autoplay` /
  [#710](https://github.com/laqieer/fireemblem8-expansion/issues/710).
- **Supported configuration or artifact:** modern AAPCS `debug` and `release`
  source builds (16 MiB default English, 32 MiB multilingual profiles, and
  downstream projects such as `FE8_PROJECT=restoration-of-grado`) with default
  `EXPANSION_STORY_AUTOPLAY=1` (`--enable-story-autoplay`), compared against
  matching `EXPANSION_STORY_AUTOPLAY=0` (`--disable-story-autoplay`) compile-time
  negative controls and in-game `OFF` (`0`) runtime negative controls.
- **Prerequisites and clean starting state:** repository root with Python 3,
  host C compiler, modern `arm-none-eabi` toolchain, and `libmGBA`. Tests write
  to isolated build roots under `build/` and leave personal saves untouched.

### Actions

1. Run
   `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest tools.gba-playtest.tests.test_story_autoplay -v`
   to execute:
   - the host C runtime harness (`story_autoplay_driver.c` compiled against the
     real `src/expansion_story_autoplay.c` under both `1` and `0`, including
     save-load → Config `OFF` → `L` pace recall, Slow/Norm/Fast pulsing
     animation phases, Shop/Arena/Link Arena exclusions, and `L` chord guards);
   - the real engine integration harness (`story_autoplay_integrations_driver.c`
     compiled against the real `src/scene.c`, `src/cgtext.c`, `src/helpbox.c`,
     and `src/expansion_story_autoplay.c` under both `1` and `0`, exercising
     mid-print `L` toggle, `TalkWaitForInput_OnIdle` auto-advance, teardown
     indicator clear on `Talk_OnEnd`/`CgText_OnEnd`/`BoxDialogue_OnClose`,
     non-skippable `CG_TEXT_FLAG_6`/`0x82` boxes, and manual-only
     `TalkChoice_OnIdle` + `YesNoChoice_Loop_KeyHandler` choices remaining
     pending even at `Fast` until explicit `A`/`B`);
   - ARM AAPCS `PlaySt`/`GameOption`/`Selector` ABI checks, dedicated `0x24`
     icon sheet checks, and 7-locale catalog checks.
2. Run
   `python3 -m unittest scripts.modernize.tests.test_expansion_config.StoryAutoPlayFlagTests -v`
   to verify `EXPANSION_STORY_AUTOPLAY` default (`1`), strict `0`/`1`
   validation, `config_fingerprint` participation, `./configure` persistence,
   and archival-lane rejection (`make -n legacy EXPANSION_STORY_AUTOPLAY=1`).
3. Run `make expansion-modern-story-autoplay-check MODERN_CONFIG=debug` and
   `make expansion-modern-story-autoplay-check MODERN_CONFIG=release` to
   execute headless `libmGBA` verification on both enabled (`1`) and disabled
   (`0`) target ROMs, covering Prologue `Talk` default-OFF pause, wait-state
   and mid-print `L` toggles, real `sTalkStateCore.str` + framebuffer
   multi-page advancement, manual `A` advance, `START` skip verified against a
   no-`START` control, live Easy Mode `BoxDialogue` (`TUTORIALTEXTBOXSTART`)
   toggle/auto-advance/close, and 15-row vs 14-row Options/Config navigation.
4. For manual playtest verification on a modern ROM (default or Restoration of
   Grado), start a New Game and enter the opening cutscene:
   - Leave inputs idle at the first `[A]` prompt and verify dialogue remains
     paused indefinitely (default `OFF`).
   - Press `L` once during dialogue, observe the pulsing top-right indicator,
     and release all buttons to watch multiple dialogue pages advance
     hands-free.
   - Press `L` again mid-cutscene to toggle `OFF`, confirm the indicator
     disappears and the next `[A]` prompt pauses indefinitely, then verify
     manual `A` advance and `START` skip work normally.
   - Open Map Menu → `Options`, scroll to the final row (`Auto-Play` /
     `自動送り` / `自动推进`), cycle `OFF` / `Slow` / `Norm` / `Fast` with
     `LEFT`/`RIGHT`, exit Options, and verify the chosen pace persists in
     cutscenes and chapter/suspend saves.

### Expected result

- In enabled builds (`EXPANSION_STORY_AUTOPLAY=1`), `Options` shows 15 rows
  with `Auto-Play` (`GAME_OPTION_STORY_AUTOPLAY = 18`) and its dedicated `0x24`
  medallion icon at row 14; `RIGHT`/`LEFT` cycles `OFF (0)` ↔ `Slow (1)` ↔
  `Norm (2)` ↔ `Fast (3)` with upper-bound clamping at `3`, persisting in
  `gPlaySt.config.storyAutoPlay` across menu exit and game/suspend saves.
- In story cutscenes (`Talk`, `CgText`, `BoxDialogue`), pressing bare `L`
  toggles between `OFF` and the last active pace (default `Norm`), displays
  1/2/3 pulsing top-right pips, plays UI select/cancel SFX, and auto-advances
  `TalkWaitForInput_OnIdle` after `135` (`Slow`), `75` (`Norm`), or `30`
  (`Fast`) frames without breaking manual `A` advance, `START`/`B` skip, or
  Yes/No choices.

### Negative control

- **Runtime default (`OFF`):** On a fresh save (`storyAutoPlay == 0`), story
  dialogue stays paused indefinitely at `TalkWaitForInput_OnIdle` (>170 idle
  frames in `libmGBA`, 500 frames in host C) with `autoAdvanceCount == 0` and
  `indicatorVisible == 0`.
- **Context & chord safety:** Shop (`gProcScr_Shop`), Arena
  (`gProcScr_ArenaUiMain`/`gProcScr_ArenaUiResults`), and Link Arena
  (`BM_FLAG_LINKARENA`) contexts reject `L` toggle, indicator display, and
  auto-advance; `L` held with `R`, `SELECT`, or `START` does not toggle;
  Yes/No and Buy/Sell choices never auto-confirm.
- **Compile-time disabled (`EXPANSION_STORY_AUTOPLAY=0`):** `Options` exposes
  only 14 rows (`maxOption == 14`), `L` presses during dialogue leave
  `gExpansionStoryAutoPlayProbe` all-zero and `storyAutoPlay == 0`,
  `config_fingerprint` differs deterministically, and explicit
  `make legacy EXPANSION_STORY_AUTOPLAY=1` fails before compilation.

### Interactions and save compatibility

Independent of starter gameplay flags, localization profiles (`en`, `ja`,
`zh-Hans`, `fr`, `de`, `es`, `it`, `qps-ploc`), flashcart safety, debug tools,
and autoplay. `struct PlaySt_OptionBits` remains `0x8` bytes and `struct PlaySt`
remains `0x4C` bytes with zero `EXPANSION_SAVE_COMPAT_EPOCH` change (`2`
default, `256` Restoration of Grado); existing saves default cleanly to `OFF`.

### Automation

- `GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest tools.gba-playtest.tests.test_story_autoplay -v`
  — `tools/gba-playtest/tests/test_story_autoplay.py`,
  `tools/gba-playtest/tests/c/story_autoplay_driver.c`, and
  `tools/gba-playtest/tests/c/story_autoplay_integrations_driver.c` (real
  `src/scene.c`, `src/cgtext.c`, and `src/helpbox.c` enabled/disabled
  integrations including mid-print `L` toggle, teardown, and manual-only
  `TalkChoice_OnIdle`/`YesNoChoice_Loop_KeyHandler`).
- `python3 -m unittest scripts.modernize.tests.test_expansion_config.StoryAutoPlayFlagTests -v`
  — `scripts/modernize/tests/test_expansion_config.py`.
- `make expansion-modern-story-autoplay-check MODERN_CONFIG=debug` and
  `make expansion-modern-story-autoplay-check MODERN_CONFIG=release` —
  `tools/gba-playtest/run_story_autoplay_checks.py` (live `libmGBA` `Talk`
  wait + mid-print `L` toggle + `sTalkStateCore.str`/framebuffer multi-page
  advancement + `START` vs no-`START` control, live Easy Mode `BoxDialogue`,
  and 15-row vs 14-row Config menu).

No manual-only criterion blocks delivery; all functional, ABI, localization,
and live emulator assertions are automated.

### Cleanup and limitations

Temporary build and playtest runtime directories under
`build/expansion-modern-story-autoplay-*` and
`build/expansion-modern/*/aapcs/story-autoplay-runtime` are cleaned by
`make clean_fast`. Reading pace is frame-based (no GBA voice playback exists).
