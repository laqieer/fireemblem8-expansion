#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "bmshop.h"
#include "ctc.h"
#include "expansion_story_autoplay.h"
#include "hardware.h"
#include "proc.h"
#include "soundwrapper.h"
#include "constants/songs.h"

/* Host stubs for GBA runtime globals/functions referenced by
 * src/expansion_story_autoplay.c when FE8_EXPANSION_MODERN_BUILD=1. */
struct PlaySt gPlaySt;
struct BmSt gBmSt;
struct KeyStatusBuffer sKeyStatus;
struct KeyStatusBuffer *gKeyStatusPtr = &sKeyStatus;

struct ProcCmd CONST_DATA gProcScr_Shop[] = { PROC_END };
struct ProcCmd gProcScr_ArenaUiMain[] = { PROC_END };
struct ProcCmd gProcScr_ArenaUiResults[] = { PROC_END };
u16 CONST_DATA gObject_8x8[] = { 1, 0, 0, 0 };

static u32 sFakeClock = 100;
static const struct ProcCmd *sActiveProc = NULL;
static int sLastSongId = -1;
static int sSfxCallCount = 0;
static int sSpriteCallCount = 0;
static u16 sLastOam2[8];
static int sLastSpriteX[8];
static int sLastSpriteY[8];

u32 GetGameClock(void)
{
    return sFakeClock;
}

ProcPtr Proc_Find(const struct ProcCmd *script)
{
    if (sActiveProc != NULL && script == sActiveProc)
        return (ProcPtr)(uintptr_t)0x2000100;
    return NULL;
}

void m4aSongNumStart(u16 songId)
{
    sLastSongId = (int)songId;
    sSfxCallCount++;
}

void PutSprite(int layer, int x, int y, const u16 *object, int oam2)
{
    (void)layer;
    (void)object;
    if (sSpriteCallCount < 8)
    {
        sLastSpriteX[sSpriteCallCount] = x;
        sLastSpriteY[sSpriteCallCount] = y;
        sLastOam2[sSpriteCallCount] = (u16)oam2;
    }
    sSpriteCallCount++;
}

static void ResetHostState(void)
{
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(&sKeyStatus, 0, sizeof(sKeyStatus));
    memset(&gExpansionStoryAutoPlayProbe, 0, sizeof(gExpansionStoryAutoPlayProbe));
    sFakeClock = 100;
    sActiveProc = NULL;
    sLastSongId = -1;
    sSfxCallCount = 0;
    sSpriteCallCount = 0;
}

static void TestPureDecisions(void)
{
    u8 lastActive = 0;

    assert(ExpansionStoryAutoPlay_SanitizeMode(0) == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(ExpansionStoryAutoPlay_SanitizeMode(1) == EXPANSION_STORY_AUTOPLAY_SLOW);
    assert(ExpansionStoryAutoPlay_SanitizeMode(2) == EXPANSION_STORY_AUTOPLAY_NORM);
    assert(ExpansionStoryAutoPlay_SanitizeMode(3) == EXPANSION_STORY_AUTOPLAY_FAST);
    assert(ExpansionStoryAutoPlay_SanitizeMode(4) == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(ExpansionStoryAutoPlay_SanitizeMode(0xFF) == EXPANSION_STORY_AUTOPLAY_OFF);

    assert(ExpansionStoryAutoPlay_GetDelayFrames(EXPANSION_STORY_AUTOPLAY_OFF) == 0u);
    assert(ExpansionStoryAutoPlay_GetDelayFrames(EXPANSION_STORY_AUTOPLAY_SLOW) == 135u);
    assert(ExpansionStoryAutoPlay_GetDelayFrames(EXPANSION_STORY_AUTOPLAY_NORM) == 75u);
    assert(ExpansionStoryAutoPlay_GetDelayFrames(EXPANSION_STORY_AUTOPLAY_FAST) == 30u);
    assert(ExpansionStoryAutoPlay_GetDelayFrames(9) == 0u);

    /* OFF with zeroed memory defaults to NORM; toggling OFF remembers pace; toggling ON restores it. */
    assert(ExpansionStoryAutoPlay_ComputeToggledMode(EXPANSION_STORY_AUTOPLAY_OFF, &lastActive)
        == EXPANSION_STORY_AUTOPLAY_NORM);
    assert(lastActive == EXPANSION_STORY_AUTOPLAY_NORM);

    assert(ExpansionStoryAutoPlay_ComputeToggledMode(EXPANSION_STORY_AUTOPLAY_SLOW, &lastActive)
        == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(lastActive == EXPANSION_STORY_AUTOPLAY_SLOW);
    assert(ExpansionStoryAutoPlay_ComputeToggledMode(EXPANSION_STORY_AUTOPLAY_OFF, &lastActive)
        == EXPANSION_STORY_AUTOPLAY_SLOW);

    assert(ExpansionStoryAutoPlay_ComputeToggledMode(EXPANSION_STORY_AUTOPLAY_FAST, &lastActive)
        == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(lastActive == EXPANSION_STORY_AUTOPLAY_FAST);
    assert(ExpansionStoryAutoPlay_ComputeToggledMode(EXPANSION_STORY_AUTOPLAY_OFF, &lastActive)
        == EXPANSION_STORY_AUTOPLAY_FAST);

    /* Hotkey chord guard: bare L toggles, chords and other buttons do not. */
    assert(ExpansionStoryAutoPlay_ShouldToggleForKeys(L_BUTTON, L_BUTTON) == TRUE);
    assert(ExpansionStoryAutoPlay_ShouldToggleForKeys(L_BUTTON, L_BUTTON | A_BUTTON) == TRUE);
    assert(ExpansionStoryAutoPlay_ShouldToggleForKeys(L_BUTTON, L_BUTTON | R_BUTTON) == FALSE);
    assert(ExpansionStoryAutoPlay_ShouldToggleForKeys(L_BUTTON, L_BUTTON | SELECT_BUTTON) == FALSE);
    assert(ExpansionStoryAutoPlay_ShouldToggleForKeys(L_BUTTON, L_BUTTON | START_BUTTON) == FALSE);
    assert(ExpansionStoryAutoPlay_ShouldToggleForKeys(A_BUTTON, A_BUTTON) == FALSE);
    assert(ExpansionStoryAutoPlay_ShouldToggleForKeys(R_BUTTON, R_BUTTON) == FALSE);
    assert(ExpansionStoryAutoPlay_ShouldToggleForKeys(0, L_BUTTON) == FALSE);
}

static void TestPlayStBitfieldIsolation(void)
{
    u8 mode;

    memset(&gPlaySt, 0, sizeof(gPlaySt));
    gPlaySt.config.textSpeed = 3;
    gPlaySt.config.animationType = 2;
    gPlaySt.config.debugControlRed = 3;
    gPlaySt.config.debugControlGreen = 2;
    gPlaySt.config.unk43_4 = 5;

    for (mode = 0; mode < 4; mode++)
    {
        gPlaySt.config.storyAutoPlay = mode;
        assert(gPlaySt.config.storyAutoPlay == mode);
        assert(gPlaySt.config.textSpeed == 3);
        assert(gPlaySt.config.animationType == 2);
        assert(gPlaySt.config.debugControlRed == 3);
        assert(gPlaySt.config.debugControlGreen == 2);
        assert(gPlaySt.config.unk43_4 == 5);
    }
}

#if FE8_EXPANSION_STORY_AUTOPLAY
static void TestSaveLoadConfigOffRecall(void)
{
    /* Fresh zeroed runtime state simulating a loaded save with Slow already set
     * directly into gPlaySt.config.storyAutoPlay before SetMode or GetMode runs. */
    ResetHostState();
    gPlaySt.config.storyAutoPlay = EXPANSION_STORY_AUTOPLAY_SLOW;

    /* Switching Slow -> OFF in Config must preserve Slow as remembered pace. */
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_OFF);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.lastActiveMode == EXPANSION_STORY_AUTOPLAY_SLOW);

    /* Next dialogue L press must restore Slow (not default Norm). */
    sKeyStatus.newKeys = L_BUTTON;
    sKeyStatus.heldKeys = L_BUTTON;
    sFakeClock = 50;
    assert(ExpansionStoryAutoPlay_PollToggleHotkey(TRUE) == TRUE);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_SLOW);
    assert(gPlaySt.config.storyAutoPlay == EXPANSION_STORY_AUTOPLAY_SLOW);

    /* Repeat for Fast restored directly via save load -> Config OFF -> L. */
    gPlaySt.config.storyAutoPlay = EXPANSION_STORY_AUTOPLAY_FAST;
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.lastActiveMode == EXPANSION_STORY_AUTOPLAY_FAST);
    sFakeClock = 51;
    assert(ExpansionStoryAutoPlay_PollToggleHotkey(TRUE) == TRUE);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_FAST);
}

static void TestEnabledRuntime(void)
{
    short waitFrames = 0;
    int i;

    TestSaveLoadConfigOffRecall();
    ResetHostState();

    /* Default OFF: never auto-advances across 500 frames and emits 0 sprites. */
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    for (i = 0; i < 500; i++)
    {
        assert(ExpansionStoryAutoPlay_TickWait(&waitFrames) == FALSE);
        assert(waitFrames == 0);
    }
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 0);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
    assert(gExpansionStoryAutoPlayProbe.autoAdvanceCount == 0);

    /* Exact pace thresholds: Slow=135, Norm=75, Fast=30. */
    {
        const u8 modes[3] = {
            EXPANSION_STORY_AUTOPLAY_SLOW,
            EXPANSION_STORY_AUTOPLAY_NORM,
            EXPANSION_STORY_AUTOPLAY_FAST,
        };
        const u16 delays[3] = { 135u, 75u, 30u };
        int m;

        for (m = 0; m < 3; m++)
        {
            ExpansionStoryAutoPlay_SetMode(modes[m]);
            assert(ExpansionStoryAutoPlay_GetMode() == modes[m]);
            assert(gPlaySt.config.storyAutoPlay == modes[m]);
            waitFrames = 0;
            for (i = 1; i < (int)delays[m]; i++)
            {
                assert(ExpansionStoryAutoPlay_TickWait(&waitFrames) == FALSE);
                assert(waitFrames == i);
            }
            assert(ExpansionStoryAutoPlay_TickWait(&waitFrames) == TRUE);
            assert(waitFrames == 0);
            assert(gExpansionStoryAutoPlayProbe.lastAdvanceDelay == delays[m]);
        }
        assert(gExpansionStoryAutoPlayProbe.autoAdvanceCount == 3);
    }

    /* Set Slow, toggle OFF via L, verify per-frame idempotency, then toggle ON -> recalls Slow! */
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_SLOW);
    sKeyStatus.newKeys = L_BUTTON;
    sKeyStatus.heldKeys = L_BUTTON;
    sFakeClock = 200;
    assert(ExpansionStoryAutoPlay_PollToggleHotkey(TRUE) == TRUE);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(sLastSongId == SONG_SE_SYS_WINDOW_CANSEL1);
    assert(gExpansionStoryAutoPlayProbe.toggleOffCount == 1);
    /* Second call on the same clock frame must be a no-op (prevents sibling/child double-toggle). */
    assert(ExpansionStoryAutoPlay_PollToggleHotkey(TRUE) == FALSE);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.toggleOffCount == 1);

    /* Next frame: press L -> recalls SLOW! */
    sFakeClock = 201;
    assert(ExpansionStoryAutoPlay_PollToggleHotkey(TRUE) == TRUE);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_SLOW);
    assert(sLastSongId == SONG_SE_SYS_WINDOW_SELECT1);
    assert(gExpansionStoryAutoPlayProbe.toggleOnCount == 1);

    /* Visual indicator draws 1/2/3 sprites for Slow/Norm/Fast and is per-frame idempotent. */
    sSpriteCallCount = 0;
    sFakeClock = 300;
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_NORM);
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 2);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 1);
    assert(sLastSpriteY[0] == 4 && sLastSpriteY[1] == 4);
    /* Second draw on the same frame must not duplicate sprites. */
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 2);
    /* Disallowing visual hides indicator cleanly. */
    sFakeClock = 301;
    ExpansionStoryAutoPlay_DrawIndicator(FALSE);
    assert(sSpriteCallCount == 2);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
    /* Re-show indicator, then OnDialogueEnd must clear indicatorVisible to 0. */
    sFakeClock = 302;
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 1);
    ExpansionStoryAutoPlay_OnDialogueEnd();
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);

    /* All three paces (Slow=1, Norm=2, Fast=3) must animate across 16-frame phases. */
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_SLOW);
    sSpriteCallCount = 0;
    sFakeClock = 320; /* (320 >> 4) & 1 == 0 -> tile 0x08 */
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 1);
    assert(sLastOam2[0] == OAM2_CHR(0x08));
    sSpriteCallCount = 0;
    sFakeClock = 336; /* (336 >> 4) & 1 == 1 -> tile 0x09 */
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 1);
    assert(sLastOam2[0] == OAM2_CHR(0x09));

    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_NORM);
    sSpriteCallCount = 0;
    sFakeClock = 320; /* phase 0 -> [0x08, 0x09] */
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 2);
    assert(sLastOam2[0] == OAM2_CHR(0x08) && sLastOam2[1] == OAM2_CHR(0x09));
    sSpriteCallCount = 0;
    sFakeClock = 336; /* phase 1 -> [0x09, 0x08] */
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 2);
    assert(sLastOam2[0] == OAM2_CHR(0x09) && sLastOam2[1] == OAM2_CHR(0x08));

    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_FAST);
    sSpriteCallCount = 0;
    sFakeClock = 384; /* (384 >> 4) % 3 == 0 -> [0x08, 0x09, 0x09] */
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 3);
    assert(sLastOam2[0] == OAM2_CHR(0x08) && sLastOam2[1] == OAM2_CHR(0x09) && sLastOam2[2] == OAM2_CHR(0x09));
    sSpriteCallCount = 0;
    sFakeClock = 400; /* (400 >> 4) % 3 == 1 -> [0x09, 0x08, 0x09] */
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 3);
    assert(sLastOam2[0] == OAM2_CHR(0x09) && sLastOam2[1] == OAM2_CHR(0x08) && sLastOam2[2] == OAM2_CHR(0x09));
    sSpriteCallCount = 0;
    sFakeClock = 416; /* (416 >> 4) % 3 == 2 -> [0x09, 0x09, 0x08] */
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 3);
    assert(sLastOam2[0] == OAM2_CHR(0x09) && sLastOam2[1] == OAM2_CHR(0x09) && sLastOam2[2] == OAM2_CHR(0x08));

    /* Context exclusions: Shop, ArenaMain, ArenaResults, Link Arena all block toggle/tick/draw. */
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_FAST);
    waitFrames = 10;
    sActiveProc = gProcScr_Shop;
    sFakeClock = 400;
    assert(ExpansionStoryAutoPlay_IsContextEligible() == FALSE);
    assert(ExpansionStoryAutoPlay_PollToggleHotkey(TRUE) == FALSE);
    assert(ExpansionStoryAutoPlay_TickWait(&waitFrames) == FALSE);
    assert(waitFrames == 0);
    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);

    sActiveProc = gProcScr_ArenaUiMain;
    assert(ExpansionStoryAutoPlay_IsContextEligible() == FALSE);
    assert(ExpansionStoryAutoPlay_TickWait(&waitFrames) == FALSE);

    sActiveProc = gProcScr_ArenaUiResults;
    assert(ExpansionStoryAutoPlay_IsContextEligible() == FALSE);
    assert(ExpansionStoryAutoPlay_TickWait(&waitFrames) == FALSE);

    sActiveProc = NULL;
    gBmSt.gameStateBits = BM_FLAG_LINKARENA;
    assert(ExpansionStoryAutoPlay_IsContextEligible() == FALSE);
    assert(ExpansionStoryAutoPlay_TickWait(&waitFrames) == FALSE);
    assert(gExpansionStoryAutoPlayProbe.blockedContextCount == 4);
}
#else
static void TestDisabledRuntime(void)
{
    short waitFrames = 12;
    int i;

    ResetHostState();

    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_FAST);
    assert(gPlaySt.config.storyAutoPlay == 0);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(ExpansionStoryAutoPlay_IsContextEligible() == FALSE);

    sKeyStatus.newKeys = L_BUTTON;
    sKeyStatus.heldKeys = L_BUTTON;
    assert(ExpansionStoryAutoPlay_PollToggleHotkey(TRUE) == FALSE);
    assert(sSfxCallCount == 0);

    for (i = 0; i < 200; i++)
    {
        assert(ExpansionStoryAutoPlay_TickWait(&waitFrames) == FALSE);
        assert(waitFrames == 0);
    }

    ExpansionStoryAutoPlay_DrawIndicator(TRUE);
    assert(sSpriteCallCount == 0);
    assert(gExpansionStoryAutoPlayProbe.featureEnabled == 0);
    assert(gExpansionStoryAutoPlayProbe.autoAdvanceCount == 0);
    assert(gExpansionStoryAutoPlayProbe.toggleOnCount == 0);
}
#endif

int main(void)
{
    TestPureDecisions();
    TestPlayStBitfieldIsolation();
#if FE8_EXPANSION_STORY_AUTOPLAY
    TestEnabledRuntime();
    puts("story_autoplay_driver: enabled OK");
#else
    TestDisabledRuntime();
    puts("story_autoplay_driver: disabled OK");
#endif
    return 0;
}
