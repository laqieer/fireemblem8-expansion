#include "global.h"
#include "expansion_story_autoplay.h"

#if FE8_EXPANSION_MODERN_BUILD
#include "bmshop.h"
#include "ctc.h"
#include "hardware.h"
#include "m4a.h"
#include "proc.h"
#include "soundwrapper.h"
#include "constants/songs.h"
#endif

#if FE8_EXPANSION_MODERN_BUILD
EWRAM_DATA struct ExpansionStoryAutoPlayProbe gExpansionStoryAutoPlayProbe = { 0 };
#endif

u8 ExpansionStoryAutoPlay_SanitizeMode(u8 mode)
{
    if (mode < EXPANSION_STORY_AUTOPLAY_MODE_COUNT)
        return mode;

    return EXPANSION_STORY_AUTOPLAY_OFF;
}

u16 ExpansionStoryAutoPlay_GetDelayFrames(u8 mode)
{
    switch (ExpansionStoryAutoPlay_SanitizeMode(mode))
    {
        case EXPANSION_STORY_AUTOPLAY_SLOW:
            return EXPANSION_STORY_AUTOPLAY_DELAY_SLOW;
        case EXPANSION_STORY_AUTOPLAY_NORM:
            return EXPANSION_STORY_AUTOPLAY_DELAY_NORM;
        case EXPANSION_STORY_AUTOPLAY_FAST:
            return EXPANSION_STORY_AUTOPLAY_DELAY_FAST;
        case EXPANSION_STORY_AUTOPLAY_OFF:
        default:
            return 0u;
    }
}

u8 ExpansionStoryAutoPlay_ComputeToggledMode(u8 currentMode, u8 *lastActiveMode)
{
    u8 sanitized = ExpansionStoryAutoPlay_SanitizeMode(currentMode);

    if (sanitized != EXPANSION_STORY_AUTOPLAY_OFF)
    {
        if (lastActiveMode != NULL)
            *lastActiveMode = sanitized;
        return EXPANSION_STORY_AUTOPLAY_OFF;
    }

    if (lastActiveMode != NULL)
    {
        u8 remembered = ExpansionStoryAutoPlay_SanitizeMode(*lastActiveMode);
        if (remembered != EXPANSION_STORY_AUTOPLAY_OFF)
            return remembered;

        *lastActiveMode = EXPANSION_STORY_AUTOPLAY_DEFAULT_ACTIVE_MODE;
    }

    return EXPANSION_STORY_AUTOPLAY_DEFAULT_ACTIVE_MODE;
}

bool8 ExpansionStoryAutoPlay_ShouldToggleForKeys(u16 newKeys, u16 heldKeys)
{
    if ((newKeys & EXPANSION_STORY_AUTOPLAY_TOGGLE_KEY) == 0)
        return FALSE;

    if ((heldKeys & EXPANSION_STORY_AUTOPLAY_CHORD_MASK) != 0)
        return FALSE;

    return TRUE;
}

#if FE8_EXPANSION_MODERN_BUILD && FE8_EXPANSION_STORY_AUTOPLAY

extern struct ProcCmd gProcScr_ArenaUiMain[];
extern struct ProcCmd gProcScr_ArenaUiResults[];

struct StoryAutoPlayRuntimeState
{
    u8 lastActiveMode;
    u8 hasToggled;
    u8 hasDrawn;
    u8 pad;
    u32 lastToggleClock;
    u32 lastDrawClock;
};

static EWRAM_DATA struct StoryAutoPlayRuntimeState sStoryAutoPlayRuntime = { 0 };

static u8 GetRememberedActiveMode(void)
{
    u8 saved = ExpansionStoryAutoPlay_SanitizeMode(sStoryAutoPlayRuntime.lastActiveMode);

    if (saved == EXPANSION_STORY_AUTOPLAY_OFF)
        saved = EXPANSION_STORY_AUTOPLAY_DEFAULT_ACTIVE_MODE;

    sStoryAutoPlayRuntime.lastActiveMode = saved;
    return saved;
}

u8 ExpansionStoryAutoPlay_GetMode(void)
{
    u8 mode = ExpansionStoryAutoPlay_SanitizeMode((u8)gPlaySt.config.storyAutoPlay);

    if (mode != EXPANSION_STORY_AUTOPLAY_OFF)
        sStoryAutoPlayRuntime.lastActiveMode = mode;

    gExpansionStoryAutoPlayProbe.featureEnabled = 1;
    gExpansionStoryAutoPlayProbe.activeMode = mode;
    gExpansionStoryAutoPlayProbe.lastActiveMode = GetRememberedActiveMode();
    return mode;
}

void ExpansionStoryAutoPlay_SetMode(u8 mode)
{
    u8 previous = ExpansionStoryAutoPlay_SanitizeMode((u8)gPlaySt.config.storyAutoPlay);
    u8 sanitized = ExpansionStoryAutoPlay_SanitizeMode(mode);

    if (sanitized != EXPANSION_STORY_AUTOPLAY_OFF)
        sStoryAutoPlayRuntime.lastActiveMode = sanitized;
    else if (previous != EXPANSION_STORY_AUTOPLAY_OFF)
        sStoryAutoPlayRuntime.lastActiveMode = previous;

    gPlaySt.config.storyAutoPlay = sanitized;
    gExpansionStoryAutoPlayProbe.featureEnabled = 1;
    gExpansionStoryAutoPlayProbe.activeMode = sanitized;
    gExpansionStoryAutoPlayProbe.lastActiveMode = GetRememberedActiveMode();
}

bool8 ExpansionStoryAutoPlay_IsContextEligible(void)
{
    if ((gBmSt.gameStateBits & BM_FLAG_LINKARENA) != 0)
        return FALSE;

    if (Proc_Find(gProcScr_Shop) != NULL)
        return FALSE;

    if (Proc_Find(gProcScr_ArenaUiMain) != NULL)
        return FALSE;

    if (Proc_Find(gProcScr_ArenaUiResults) != NULL)
        return FALSE;

    return TRUE;
}

bool8 ExpansionStoryAutoPlay_PollToggleHotkey(bool8 playSfx)
{
    u32 clock;
    u8 current;
    u8 next;

    gExpansionStoryAutoPlayProbe.featureEnabled = 1;

    if (!ExpansionStoryAutoPlay_IsContextEligible())
        return FALSE;

    if (!ExpansionStoryAutoPlay_ShouldToggleForKeys(
            gKeyStatusPtr->newKeys, gKeyStatusPtr->heldKeys))
        return FALSE;

    clock = GetGameClock();
    if (sStoryAutoPlayRuntime.hasToggled && sStoryAutoPlayRuntime.lastToggleClock == clock)
        return FALSE;

    sStoryAutoPlayRuntime.hasToggled = 1;
    sStoryAutoPlayRuntime.lastToggleClock = clock;

    current = ExpansionStoryAutoPlay_GetMode();
    next = ExpansionStoryAutoPlay_ComputeToggledMode(
        current, &sStoryAutoPlayRuntime.lastActiveMode);
    ExpansionStoryAutoPlay_SetMode(next);

    if (next != EXPANSION_STORY_AUTOPLAY_OFF)
    {
        gExpansionStoryAutoPlayProbe.toggleOnCount++;
        if (playSfx)
            PlaySoundEffect(SONG_SE_SYS_WINDOW_SELECT1);
    }
    else
    {
        gExpansionStoryAutoPlayProbe.toggleOffCount++;
        if (playSfx)
            PlaySoundEffect(SONG_SE_SYS_WINDOW_CANSEL1);
    }

    return TRUE;
}

bool8 ExpansionStoryAutoPlay_TickWait(short *waitFrames)
{
    u8 mode;
    u16 delay;

    gExpansionStoryAutoPlayProbe.featureEnabled = 1;

    if (waitFrames == NULL)
        return FALSE;

    if (!ExpansionStoryAutoPlay_IsContextEligible())
    {
        *waitFrames = 0;
        gExpansionStoryAutoPlayProbe.blockedContextCount++;
        return FALSE;
    }

    mode = ExpansionStoryAutoPlay_GetMode();
    if (mode == EXPANSION_STORY_AUTOPLAY_OFF)
    {
        *waitFrames = 0;
        return FALSE;
    }

    delay = ExpansionStoryAutoPlay_GetDelayFrames(mode);
    if (delay == 0u)
    {
        *waitFrames = 0;
        return FALSE;
    }

    if (*waitFrames < 0)
        *waitFrames = 0;

    (*waitFrames)++;
    if ((u16)(*waitFrames) >= delay)
    {
        *waitFrames = 0;
        gExpansionStoryAutoPlayProbe.autoAdvanceCount++;
        gExpansionStoryAutoPlayProbe.lastAdvanceDelay = delay;
        return TRUE;
    }

    return FALSE;
}

void ExpansionStoryAutoPlay_RecordManualAdvance(void)
{
    gExpansionStoryAutoPlayProbe.manualAdvanceCount++;
}

void ExpansionStoryAutoPlay_DrawIndicator(bool8 allowVisual)
{
    u8 mode;
    u32 clock;
    int count;
    int baseX;
    int activeIdx;
    int i;

    if (!allowVisual || !ExpansionStoryAutoPlay_IsContextEligible())
    {
        gExpansionStoryAutoPlayProbe.indicatorVisible = 0;
        return;
    }

    mode = ExpansionStoryAutoPlay_GetMode();
    if (mode == EXPANSION_STORY_AUTOPLAY_OFF)
    {
        gExpansionStoryAutoPlayProbe.indicatorVisible = 0;
        return;
    }

    clock = GetGameClock();
    if (sStoryAutoPlayRuntime.hasDrawn && sStoryAutoPlayRuntime.lastDrawClock == clock)
        return;

    sStoryAutoPlayRuntime.hasDrawn = 1;
    sStoryAutoPlayRuntime.lastDrawClock = clock;
    gExpansionStoryAutoPlayProbe.indicatorVisible = 1;

    /* Render 1/2/3 right-facing chevrons (Slow/Norm/Fast) in top-right safe
     * margin using gGfx_MiscUiGraphics tiles 0x08 (large '>') and 0x09
     * (compact '>'), requiring zero additional OBJ VRAM allocation. */
    count = (int)mode;
    baseX = 232 - count * 6;

    if (count == 1)
    {
        u16 oam2 = (((clock >> 4) & 1u) == 0u) ? OAM2_CHR(0x08) : OAM2_CHR(0x09);
        PutSprite(0, baseX, 4, gObject_8x8, oam2);
    }
    else
    {
        activeIdx = (int)((clock >> 4) % (u32)count);
        for (i = 0; i < count; i++)
        {
            u16 oam2 = (i == activeIdx) ? OAM2_CHR(0x08) : OAM2_CHR(0x09);
            PutSprite(0, baseX + i * 6, 4, gObject_8x8, oam2);
        }
    }
}

void ExpansionStoryAutoPlay_OnDialogueEnd(void)
{
    gExpansionStoryAutoPlayProbe.indicatorVisible = 0;
}

#else

u8 ExpansionStoryAutoPlay_GetMode(void)
{
    return EXPANSION_STORY_AUTOPLAY_OFF;
}

void ExpansionStoryAutoPlay_SetMode(u8 mode)
{
    (void)mode;
}

bool8 ExpansionStoryAutoPlay_IsContextEligible(void)
{
    return FALSE;
}

bool8 ExpansionStoryAutoPlay_PollToggleHotkey(bool8 playSfx)
{
    (void)playSfx;
    return FALSE;
}

bool8 ExpansionStoryAutoPlay_TickWait(short *waitFrames)
{
    if (waitFrames != NULL)
        *waitFrames = 0;
    return FALSE;
}

void ExpansionStoryAutoPlay_RecordManualAdvance(void)
{
}

void ExpansionStoryAutoPlay_DrawIndicator(bool8 allowVisual)
{
    (void)allowVisual;
}

void ExpansionStoryAutoPlay_OnDialogueEnd(void)
{
}

#endif
