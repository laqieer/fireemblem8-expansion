#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "bmshop.h"
#include "cgtext.h"
#include "ctc.h"
#include "expansion_story_autoplay.h"
#include "fontgrp.h"
#include "hardware.h"
#include "helpbox.h"
#include "proc.h"
#include "scene.h"
#include "soundwrapper.h"
#include "constants/songs.h"

/* Real production functions from src/scene.c, src/cgtext.c, src/helpbox.c */
extern struct ProcCmd gProcScr_TalkShiftClearAll[];
extern struct ProcCmd gProcScr_TalkShiftClear[];
extern void BoxDialogue_OnIdle(struct ProcBoxDialogue *proc);
extern void BoxDialogue_OnClose(void);
extern void YesNoChoice_Loop_KeyHandler(struct YesNoChoiceProc *proc);
extern void SetDialogueBoxConfig(u16 config);

/* Minimal GBA runtime globals/stubs needed by the real linked production functions. */
struct PlaySt gPlaySt;
struct BmSt gBmSt;
struct KeyStatusBuffer sKeyStatus;
struct KeyStatusBuffer *gKeyStatusPtr = &sKeyStatus;

u16 gBG0TilemapBuffer[0x400];
u16 gBG1TilemapBuffer[0x400];
u16 gBG2TilemapBuffer[0x400];
u16 gBG3TilemapBuffer[0x400];

struct ProcCmd CONST_DATA gProcScr_Shop[] = { PROC_END };
struct ProcCmd gProcScr_ArenaUiMain[] = { PROC_END };
struct ProcCmd gProcScr_ArenaUiResults[] = { PROC_END };
u16 CONST_DATA gObject_8x8[] = { 1, 0, 0, 0 };

static u32 sClock = 10;
static int sProcBreakCount = 0;
static int sProcGotoCount = 0;
static int sLastProcGotoLabel = -1;
static int sSpriteCount = 0;
static int sSfxCount = 0;
static int sDialogueSkipCount = 0;
static const struct ProcCmd *sActiveFindScript = NULL;
static struct Proc sActiveFindDummyProc;

u32 GetGameClock(void) { return sClock; }
ProcPtr Proc_Find(const struct ProcCmd *script)
{
    if (sActiveFindScript != NULL && script == sActiveFindScript)
        return &sActiveFindDummyProc;
    return NULL;
}
void Proc_Break(ProcPtr proc) { (void)proc; sProcBreakCount++; }
void Proc_Goto(ProcPtr proc, int label) { (void)proc; sProcGotoCount++; sLastProcGotoLabel = label; }
void Proc_End(ProcPtr proc) { (void)proc; }
void Proc_EndEach(const struct ProcCmd *script) { (void)script; }
void Proc_BreakEach(const struct ProcCmd *script) { (void)script; }
void SetTextFont(struct Font *font) { (void)font; }
void SpriteText_DrawBackground(struct Text *th) { (void)th; }
void SpriteText_DrawBackgroundExt(struct Text *th, u32 line) { (void)th; (void)line; }
void m4aSongNumStart(u16 songId) { (void)songId; sSfxCount++; }
void PutSprite(int layer, int x, int y, const u16 *obj, int oam2)
{
    (void)layer; (void)x; (void)y; (void)obj; (void)oam2;
    sSpriteCount++;
}
void DisplayUiHand(int x, int y) { (void)x; (void)y; }
void BG_Fill(void *dest, int b) { (void)dest; (void)b; }
void BG_EnableSyncByMask(int mask) { (void)mask; }
u16 *BG_GetMapBuffer(int bg) { (void)bg; return gBG1TilemapBuffer; }
void TileMap_FillRect(u16 *locs, int width, int height, int fillValue)
{
    (void)locs; (void)width; (void)height; (void)fillValue;
}
void SetDialogueSkipEvBit(void) { sDialogueSkipCount++; }
void SetFaceDisplayBitsById(int slot, int disp) { (void)slot; (void)disp; }
int GetFaceDisplayBitsById(int slot) { (void)slot; return 0; }
void SetSecondaryHBlankHandler(void (*func)(void)) { (void)func; }
void SetTextFontGlyphs(int glyphSet) { (void)glyphSet; }
bool IsBattleDeamonActive(void) { return FALSE; }

static void ResetAll(void)
{
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(&sKeyStatus, 0, sizeof(sKeyStatus));
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_NORM);
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_OFF);
    memset(&gExpansionStoryAutoPlayProbe, 0, sizeof(gExpansionStoryAutoPlayProbe));
    ClearAllTalkFlags();
    SetCgTextFlags(0);
    SetDialogueBoxConfig(0);
    SetTalkChoiceResult(0);
    sClock = 10;
    sProcBreakCount = 0;
    sProcGotoCount = 0;
    sLastProcGotoLabel = -1;
    sSpriteCount = 0;
    sSfxCount = 0;
    sDialogueSkipCount = 0;
    sActiveFindScript = NULL;
}

static void TestSceneTalkMidPrintAndChoice(void)
{
    struct Proc dummyListener;
    struct Proc waitProc;
    struct TalkChoiceProc choiceProc;
    static const struct ChoiceEntryInfo choices[2] = { { 0x843, NULL }, { 0x844, NULL } };
    int i;

    ResetAll();
    memset(&dummyListener, 0, sizeof(dummyListener));
    memset(&waitProc, 0, sizeof(waitProc));
    memset(&choiceProc, 0, sizeof(choiceProc));

    /* L toggle during [2NL] full-clear transition (gProcScr_TalkShiftClearAll). */
    sActiveFindScript = gProcScr_TalkShiftClearAll;
    sKeyStatus.newKeys = L_BUTTON;
    sKeyStatus.heldKeys = L_BUTTON;
    sClock = 18;
    TalkSkipListener_OnIdle(&dummyListener);
#if FE8_EXPANSION_STORY_AUTOPLAY
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_NORM);
    assert(gExpansionStoryAutoPlayProbe.toggleOnCount == 1);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 1);
    assert(sSpriteCount == 2);
#else
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.toggleOnCount == 0);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
    assert(sSpriteCount == 0);
#endif

    /* L toggle during line-scroll transition (gProcScr_TalkShiftClear). */
    sActiveFindScript = gProcScr_TalkShiftClear;
    sClock = 19;
    TalkSkipListener_OnIdle(&dummyListener);
#if FE8_EXPANSION_STORY_AUTOPLAY
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.toggleOffCount == 1);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
    assert(sSpriteCount == 2);
#else
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.toggleOffCount == 0);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
    assert(sSpriteCount == 0);
#endif

    sActiveFindScript = NULL;
    sSpriteCount = 0;

    /* Mid-print L toggle through real TalkSkipListener_OnIdle (before TalkWaitForInput starts). */
    sKeyStatus.newKeys = L_BUTTON;
    sKeyStatus.heldKeys = L_BUTTON;
    sClock = 20;
    TalkSkipListener_OnIdle(&dummyListener);

#if FE8_EXPANSION_STORY_AUTOPLAY
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_NORM);
    assert(gExpansionStoryAutoPlayProbe.toggleOnCount == 2);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 1);
    assert(sSpriteCount == 2);

    /* Subsequent TalkWaitForInput_OnIdle auto-advances via real Proc_Break at frame 75. */
    sKeyStatus.newKeys = 0;
    sKeyStatus.heldKeys = 0;
    waitProc.unk6A = 0;
    for (i = 1; i < 75; i++)
    {
        sClock++;
        TalkWaitForInput_OnIdle(&waitProc);
        assert(sProcBreakCount == 0);
    }
    sClock++;
    TalkWaitForInput_OnIdle(&waitProc);
    assert(sProcBreakCount == 1);
    assert(gExpansionStoryAutoPlayProbe.autoAdvanceCount == 1);

    /* Real TalkChoice_OnIdle MUST stay pending even at FAST (30-frame delay) until manual A/B. */
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_FAST);
    choiceProc.selectedChoice = TALK_CHOICE_YES;
    choiceProc.choices = choices;
    sProcBreakCount = 0;
    SetTalkChoiceResult(0);
    for (i = 0; i < 200; i++)
    {
        sClock++;
        TalkChoice_OnIdle(&choiceProc);
        assert(sProcBreakCount == 0);
        assert(GetTalkChoiceResult() == 0);
    }
    /* Explicit manual A resolves choice cleanly. */
    sKeyStatus.newKeys = A_BUTTON;
    sKeyStatus.heldKeys = A_BUTTON;
    TalkChoice_OnIdle(&choiceProc);
    assert(sProcBreakCount == 1);
    assert(GetTalkChoiceResult() == TALK_CHOICE_YES);

    /* Real Talk_OnEnd clears indicatorVisible cleanly. */
    sClock++;
    sKeyStatus.newKeys = 0;
    sKeyStatus.heldKeys = 0;
    TalkSkipListener_OnIdle(&dummyListener);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 1);
    Talk_OnEnd();
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
#else
    (void)choices;
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.toggleOnCount == 0);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
    assert(sSpriteCount == 0);

    sKeyStatus.newKeys = 0;
    sKeyStatus.heldKeys = 0;
    for (i = 0; i < 200; i++)
    {
        sClock++;
        TalkWaitForInput_OnIdle(&waitProc);
        assert(sProcBreakCount == 0);
    }
    assert(gExpansionStoryAutoPlayProbe.autoAdvanceCount == 0);
#endif
}

static void TestCgTextAndYesNoChoice(void)
{
    struct CgTextMainProc cgProc;
    struct Proc waitProc;
    struct YesNoChoiceProc ynProc;
    int i;

    ResetAll();
    memset(&cgProc, 0, sizeof(cgProc));
    memset(&waitProc, 0, sizeof(waitProc));
    memset(&ynProc, 0, sizeof(ynProc));

    /* Mid-print L toggle through real CgText_0 (normal skippable CG text). */
    sKeyStatus.newKeys = L_BUTTON;
    sKeyStatus.heldKeys = L_BUTTON;
    sClock = 100;
    CgText_0(&cgProc);

#if FE8_EXPANSION_STORY_AUTOPLAY
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_NORM);
    assert(gExpansionStoryAutoPlayProbe.toggleOnCount == 1);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 1);

    /* Non-skippable CG_TEXT_FLAG_6 with B held still processes L toggle & indicator. */
    SetCgTextFlags(CG_TEXT_FLAG_6);
    sKeyStatus.newKeys = L_BUTTON | B_BUTTON;
    sKeyStatus.heldKeys = L_BUTTON | B_BUTTON;
    sClock = 101;
    CgText_0(&cgProc);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.toggleOffCount == 1);
    assert(sDialogueSkipCount == 0);

    /* Toggle back ON during CG text and confirm TalkWaitForInput_OnIdle auto-advances. */
    sKeyStatus.newKeys = L_BUTTON;
    sKeyStatus.heldKeys = L_BUTTON;
    sClock = 102;
    CgText_0(&cgProc);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_NORM);
    sKeyStatus.newKeys = 0;
    sKeyStatus.heldKeys = 0;
    for (i = 0; i < 75; i++)
    {
        sClock++;
        TalkWaitForInput_OnIdle(&waitProc);
    }
    assert(sProcBreakCount == 1);
    assert(gExpansionStoryAutoPlayProbe.autoAdvanceCount == 1);

    /* Real CgText YesNoChoice_Loop_KeyHandler stays pending even at FAST until manual B/A. */
    ExpansionStoryAutoPlay_SetMode(EXPANSION_STORY_AUTOPLAY_FAST);
    ynProc.currentChoice = TALK_CHOICE_YES;
    sProcBreakCount = 0;
    SetTalkChoiceResult(0);
    for (i = 0; i < 200; i++)
    {
        sClock++;
        YesNoChoice_Loop_KeyHandler(&ynProc);
        assert(sProcBreakCount == 0);
        assert(GetTalkChoiceResult() == 0);
    }
    sKeyStatus.newKeys = B_BUTTON;
    sKeyStatus.heldKeys = B_BUTTON;
    YesNoChoice_Loop_KeyHandler(&ynProc);
    assert(sProcBreakCount == 1);
    assert(GetTalkChoiceResult() == TALK_CHOICE_CANCEL);

    /* Real CgText_OnEnd clears indicatorVisible cleanly. */
    sClock++;
    sKeyStatus.newKeys = 0;
    sKeyStatus.heldKeys = 0;
    CgText_0(&cgProc);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 1);
    CgText_OnEnd(&cgProc);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
#else
    (void)i;
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.toggleOnCount == 0);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
    assert(sSpriteCount == 0);
#endif
}

static void TestBoxDialogueIntegration(void)
{
    struct ProcBoxDialogue boxProc;
    struct Proc waitProc;
    int i;

    ResetAll();
    memset(&boxProc, 0, sizeof(boxProc));
    memset(&waitProc, 0, sizeof(waitProc));

    /* Mid-print L toggle through real BoxDialogue_OnIdle (normal story scroll box). */
    sKeyStatus.newKeys = L_BUTTON;
    sKeyStatus.heldKeys = L_BUTTON;
    sClock = 200;
    BoxDialogue_OnIdle(&boxProc);

#if FE8_EXPANSION_STORY_AUTOPLAY
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_NORM);
    assert(gExpansionStoryAutoPlayProbe.toggleOnCount == 1);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 1);

    /* Non-skippable BoxDialogue (config 0x82) still processes L toggle & indicator. */
    SetDialogueBoxConfig(0x82);
    sKeyStatus.newKeys = L_BUTTON;
    sKeyStatus.heldKeys = L_BUTTON;
    sClock = 201;
    BoxDialogue_OnIdle(&boxProc);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.toggleOffCount == 1);

    sClock = 202;
    BoxDialogue_OnIdle(&boxProc);
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_NORM);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 1);

    /* Subsequent TalkWaitForInput_OnIdle auto-advances via real Proc_Break at frame 75. */
    sKeyStatus.newKeys = 0;
    sKeyStatus.heldKeys = 0;
    for (i = 0; i < 75; i++)
    {
        sClock++;
        TalkWaitForInput_OnIdle(&waitProc);
    }
    assert(sProcBreakCount == 1);
    assert(gExpansionStoryAutoPlayProbe.autoAdvanceCount == 1);

    /* Real BoxDialogue_OnClose clears indicatorVisible cleanly. */
    BoxDialogue_OnClose();
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
#else
    (void)i;
    assert(ExpansionStoryAutoPlay_GetMode() == EXPANSION_STORY_AUTOPLAY_OFF);
    assert(gExpansionStoryAutoPlayProbe.toggleOnCount == 0);
    assert(gExpansionStoryAutoPlayProbe.indicatorVisible == 0);
    assert(sSpriteCount == 0);
#endif
}

int main(void)
{
    TestSceneTalkMidPrintAndChoice();
    TestCgTextAndYesNoChoice();
    TestBoxDialogueIntegration();
#if FE8_EXPANSION_STORY_AUTOPLAY
    puts("story_autoplay_integrations_driver: enabled OK");
#else
    puts("story_autoplay_integrations_driver: disabled OK");
#endif
    return 0;
}
