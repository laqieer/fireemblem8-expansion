#ifndef GUARD_EXPANSION_STORY_AUTOPLAY_H
#define GUARD_EXPANSION_STORY_AUTOPLAY_H

#include "global.h"

/*
 * Story Auto-Play runtime contract (issue #710).
 *
 * Persists a 2-bit pace selection in gPlaySt.config.storyAutoPlay (default 0 =
 * OFF so vanilla dialogue pause behavior is preserved until opted in), allows
 * live toggling during story dialogue via L_BUTTON (with chord-combo guards and
 * per-frame idempotency), and auto-advances TalkWaitForInput prompts after a
 * deterministic reading delay for no-voice GBA cutscenes while never
 * auto-selecting Yes/No or Buy/Sell choices and excluding Shop/Arena/Link
 * Arena prompts.
 */

enum ExpansionStoryAutoPlayMode
{
    EXPANSION_STORY_AUTOPLAY_OFF        = 0,
    EXPANSION_STORY_AUTOPLAY_SLOW       = 1,
    EXPANSION_STORY_AUTOPLAY_NORM       = 2,
    EXPANSION_STORY_AUTOPLAY_FAST       = 3,
    EXPANSION_STORY_AUTOPLAY_MODE_COUNT = 4
};

/* Wait frames in TalkWaitForInput_OnIdle at 60 fps (after gProcScr_TalkWaitForInput's
 * built-in 8-frame PROC_SLEEP). */
#define EXPANSION_STORY_AUTOPLAY_DELAY_SLOW 135u
#define EXPANSION_STORY_AUTOPLAY_DELAY_NORM  75u
#define EXPANSION_STORY_AUTOPLAY_DELAY_FAST  30u

#define EXPANSION_STORY_AUTOPLAY_DEFAULT_ACTIVE_MODE EXPANSION_STORY_AUTOPLAY_NORM

#define EXPANSION_STORY_AUTOPLAY_TOGGLE_KEY L_BUTTON
#define EXPANSION_STORY_AUTOPLAY_CHORD_MASK (R_BUTTON | SELECT_BUTTON | START_BUTTON)

/* Relocation-independent semantic counters for host & libmGBA runtime proofs. */
struct ExpansionStoryAutoPlayProbe
{
    /* 00 */ u8 featureEnabled;
    /* 01 */ u8 activeMode;
    /* 02 */ u8 lastActiveMode;
    /* 03 */ u8 indicatorVisible;
    /* 04 */ u16 toggleOnCount;
    /* 06 */ u16 toggleOffCount;
    /* 08 */ u16 autoAdvanceCount;
    /* 0A */ u16 manualAdvanceCount;
    /* 0C */ u16 blockedContextCount;
    /* 0E */ u16 lastAdvanceDelay;
};

#if FE8_EXPANSION_MODERN_BUILD
extern struct ExpansionStoryAutoPlayProbe gExpansionStoryAutoPlayProbe;
#endif

/* Pure mode/timing/hotkey helpers (executable on host without GBA globals). */
u8 ExpansionStoryAutoPlay_SanitizeMode(u8 mode);
u16 ExpansionStoryAutoPlay_GetDelayFrames(u8 mode);
u8 ExpansionStoryAutoPlay_ComputeToggledMode(u8 currentMode, u8 *lastActiveMode);
bool8 ExpansionStoryAutoPlay_ShouldToggleForKeys(u16 newKeys, u16 heldKeys);

/* Runtime dialogue & Config menu integration helpers. */
u8 ExpansionStoryAutoPlay_GetMode(void);
void ExpansionStoryAutoPlay_SetMode(u8 mode);
bool8 ExpansionStoryAutoPlay_IsContextEligible(void);
bool8 ExpansionStoryAutoPlay_PollToggleHotkey(bool8 playSfx);
bool8 ExpansionStoryAutoPlay_TickWait(short *waitFrames);
void ExpansionStoryAutoPlay_RecordManualAdvance(void);
void ExpansionStoryAutoPlay_DrawIndicator(bool8 allowVisual);
void ExpansionStoryAutoPlay_OnDialogueEnd(void);

#endif /* GUARD_EXPANSION_STORY_AUTOPLAY_H */
