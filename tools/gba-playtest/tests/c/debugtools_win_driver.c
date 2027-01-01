/*
 * Issue #714 -- host-executed unit test driver for one-click chapter victory
 * (src/debugtools_win.c + src/bmmenu.c Map Menu callbacks + optional project
 * hook DebugTools_PrepareChapterVictory).
 */
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "proc.h"
#include "uimenu.h"
#include "bm.h"
#include "bmunit.h"
#include "bmmenu.h"
#include "chapterdata.h"
#include "worldmap.h"
#include "event.h"
#include "eventinfo.h"
#include "expansion_blue_phase_delegate.h"
#include "expansion_debugtools.h"
#include "debugtools_internal.h"
#include "constants/event-flags.h"

#define CHECK(cond) \
    do { \
        if (!(cond)) { \
            fprintf(stderr, "DEBUGTOOLS_WIN_HOST_TEST: FAIL:%d: %s\n", __LINE__, #cond); \
            return 1; \
        } \
    } while (0)

/* Minimal engine globals and deterministic call trackers. */
struct BmSt gBmSt;
struct PlaySt gPlaySt;
struct ProcCmd CONST_DATA gProc_BMapMain[] = { PROC_END };
struct ProcCmd CONST_DATA gProcScr_PlayerPhase[] = { PROC_END };

static int sEventEngineActive;
static int sBMapMainPresent;
static int sPlayerPhasePresent;
static int sPlayerPhaseGotoLabel;
static int sBattleMapKind;
static struct ChapterEventGroup sChapterEvents;
static int sHasChapterEventGroup;
static const EventScr sDummyEndingScene[1] = { 0 };
static u8 sFlags[0x100];
static int sEndSideWindowsCount;
static int sEndAllMusCount;
static int sRefreshEntityCount;
static int sRenderBmMapCount;
static int sRefreshUnitSpritesCount;
static int sCallEndEventCount;
static int sQueuedVictoryCount;
static const struct DebugToolsAction* sRegisteredAction;
static int sGuideLocked;
static int sBlueDelegateAvailable;
#ifdef TEST_STRONG_PREPARE_HOOK
static int sPrepareHookCalledChapter;
#endif

static void ResetHarness(void)
{
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gDebugToolsWinChapterProbe, 0, sizeof(gDebugToolsWinChapterProbe));
    memset(sFlags, 0, sizeof(sFlags));
    memset(&sChapterEvents, 0, sizeof(sChapterEvents));

    gPlaySt.chapterIndex = 2;
    gPlaySt.faction = FACTION_BLUE;
    sEventEngineActive = 0;
    sBMapMainPresent = 1;
    sPlayerPhasePresent = 1;
    sPlayerPhaseGotoLabel = -1;
    sBattleMapKind = BATTLEMAP_KIND_STORY;
    sHasChapterEventGroup = 1;
    sChapterEvents.endingSceneEvents = (const void*)sDummyEndingScene;
    sEndSideWindowsCount = 0;
    sEndAllMusCount = 0;
    sRefreshEntityCount = 0;
    sRenderBmMapCount = 0;
    sRefreshUnitSpritesCount = 0;
    sCallEndEventCount = 0;
    sQueuedVictoryCount = 0;
    sGuideLocked = 0;
    sBlueDelegateAvailable = 1;
#ifdef TEST_STRONG_PREPARE_HOOK
    sPrepareHookCalledChapter = -1;
#endif
}

s8 EventEngineExists(void)
{
    return (s8)sEventEngineActive;
}

ProcPtr Proc_Find(const struct ProcCmd* script)
{
    static struct Proc sBMapProc;
    static struct Proc sPlayerPhaseProc;

    if (script == gProc_BMapMain)
        return sBMapMainPresent ? &sBMapProc : NULL;
    if (script == gProcScr_PlayerPhase)
        return sPlayerPhasePresent ? &sPlayerPhaseProc : NULL;
    return NULL;
}

void Proc_Goto(ProcPtr proc, int label)
{
    if (proc != NULL)
        sPlayerPhaseGotoLabel = label;
}

u32 GetBattleMapKind(void)
{
    return (u32)sBattleMapKind;
}

const struct ChapterEventGroup* GetChapterEventDataPointer(unsigned chIndex)
{
    (void)chIndex;
    return sHasChapterEventGroup ? &sChapterEvents : NULL;
}

void SetFlag(int flag)
{
    if (flag >= 0 && flag < (int)sizeof(sFlags))
        sFlags[flag] = 1;
}

bool CheckFlag(int flag)
{
    if (flag >= 0 && flag < (int)sizeof(sFlags))
        return sFlags[flag] != 0;
    return FALSE;
}

bool IsGuideLocked(void)
{
    return sGuideLocked ? TRUE : FALSE;
}

void EndPlayerPhaseSideWindows(void) { sEndSideWindowsCount++; }
void EndAllMus(void) { sEndAllMusCount++; }
void RefreshEntityBmMaps(void) { sRefreshEntityCount++; }
void RenderBmMap(void) { sRenderBmMapCount++; }
void RefreshUnitSprites(void) { sRefreshUnitSpritesCount++; }
void CallEndEvent(void) { sCallEndEventCount++; }

void DebugTools_QueueChapterVictory(void) { sQueuedVictoryCount++; }

int DebugTools_RegisterBuiltinAction(const struct DebugToolsAction* action)
{
    sRegisteredAction = action;
    return DEBUGTOOLS_OK;
}

#if FE8_EXPANSION_BLUE_PHASE_DELEGATE
enum ExpansionBluePhaseDelegateResult ExpansionBluePhaseDelegate_GetAvailability(void)
{
    return sBlueDelegateAvailable
        ? EXPANSION_BLUE_PHASE_DELEGATE_OK
        : EXPANSION_BLUE_PHASE_DELEGATE_ERR_LOCKED;
}
#endif

#ifdef TEST_STRONG_PREPARE_HOOK
int DebugTools_PrepareChapterVictory(int chapterIndex)
{
    sPrepareHookCalledChapter = chapterIndex;
    if (chapterIndex == 12 || chapterIndex == 16)
    {
        SetFlag(22);
        return 1;
    }
    return 0;
}
#endif

int main(void)
{
    u8 ret;

    /* 1. Built-in Action #13 registration metadata */
    DebugTools_RegisterWinChapterAction();
    CHECK(sRegisteredAction != NULL);
    CHECK(sRegisteredAction->id == 13);
    CHECK(strcmp(sRegisteredAction->label, "Clear Chapter") == 0);
    CHECK(sRegisteredAction->onSelected != NULL);

    /* 2. Eligibility positive + negative matrix */
    ResetHarness();
    CHECK(DebugTools_CanTriggerChapterVictory() == 1);

    gBmSt.gameStateBits = BM_FLAG_PREPSCREEN;
    CHECK(DebugTools_CanTriggerChapterVictory() == 0);
    gBmSt.gameStateBits = BM_FLAG_LINKARENA;
    CHECK(DebugTools_CanTriggerChapterVictory() == 0);
    gBmSt.gameStateBits = 0;

    gPlaySt.faction = FACTION_RED;
    CHECK(DebugTools_CanTriggerChapterVictory() == 0);
    gPlaySt.faction = FACTION_GREEN;
    CHECK(DebugTools_CanTriggerChapterVictory() == 0);
    gPlaySt.faction = FACTION_BLUE;

    sEventEngineActive = 1;
    CHECK(DebugTools_CanTriggerChapterVictory() == 0);
    sEventEngineActive = 0;

    sBMapMainPresent = 0;
    CHECK(DebugTools_CanTriggerChapterVictory() == 0);
    sBMapMainPresent = 1;

    sPlayerPhasePresent = 0;
    CHECK(DebugTools_CanTriggerChapterVictory() == 0);
    sPlayerPhasePresent = 1;

    sChapterEvents.endingSceneEvents = NULL;
    CHECK(DebugTools_CanTriggerChapterVictory() == 0);
    sHasChapterEventGroup = 0;
    CHECK(DebugTools_CanTriggerChapterVictory() == 0);

    /* Skirmish uses EventScr_SkirmishCommonEnd regardless of chapter endingSceneEvents. */
    sBattleMapKind = BATTLEMAP_KIND_SKIRMISH;
    CHECK(DebugTools_CanTriggerChapterVictory() == 1);

    /* 3. Rejected trigger never sets EVFLAG_WIN or calls CallEndEvent */
    ResetHarness();
    gBmSt.gameStateBits = BM_FLAG_PREPSCREEN;
    CHECK(DebugTools_TriggerChapterVictory() == 0);
    CHECK(gDebugToolsWinChapterProbe.rejectCount == 1);
    CHECK(gDebugToolsWinChapterProbe.triggerCount == 0);
    CHECK(sFlags[EVFLAG_WIN] == 0);
    CHECK(sCallEndEventCount == 0);

    /* Hub action rejects cleanly when ineligible. */
    ret = sRegisteredAction->onSelected(NULL, NULL);
    CHECK(ret == MENU_ACT_SND6B);
    CHECK(sQueuedVictoryCount == 0);
    CHECK(gDebugToolsWinChapterProbe.rejectCount == 2);

    /* 4. Eligible Hub action queues victory and closes menu */
    ResetHarness();
    ret = sRegisteredAction->onSelected(NULL, NULL);
    CHECK(ret == (MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR));
    CHECK(sQueuedVictoryCount == 1);

    /* 5. Direct victory trigger performs full cleanup + EVFLAG_WIN + CallEndEvent */
    ResetHarness();
    gPlaySt.chapterIndex = 12;
    CHECK(DebugTools_TriggerChapterVictoryFromOrigin(DEBUGTOOLS_WIN_ORIGIN_HUB) == 1);
    CHECK(sEndSideWindowsCount == 1);
    CHECK(sEndAllMusCount == 1);
    CHECK(sRefreshEntityCount == 1);
    CHECK(sRenderBmMapCount == 1);
    CHECK(sRefreshUnitSpritesCount == 1);
    CHECK(sFlags[EVFLAG_WIN] == 1);
    CHECK(sFlags[EVFLAG_HIDE_BLINKING_ICON] == 1);
    CHECK(sCallEndEventCount == 1);
    CHECK(sPlayerPhaseGotoLabel == 8);
    CHECK(gDebugToolsWinChapterProbe.triggerCount == 1);
    CHECK(gDebugToolsWinChapterProbe.rejectCount == 0);
    CHECK(gDebugToolsWinChapterProbe.lastChapterIndex == 12);
    CHECK(gDebugToolsWinChapterProbe.lastBattleMapKind == BATTLEMAP_KIND_STORY);
    CHECK(gDebugToolsWinChapterProbe.lastTriggerOrigin == DEBUGTOOLS_WIN_ORIGIN_HUB);
#ifdef TEST_STRONG_PREPARE_HOOK
    CHECK(sPrepareHookCalledChapter == 12);
    CHECK(sFlags[22] == 1);
    CHECK(gDebugToolsWinChapterProbe.prepareHookCount == 1);
#else
    CHECK(gDebugToolsWinChapterProbe.prepareHookCount == 0);
#endif

    /* 6. Map Menu availability + 9-row GBA screen cap enforcement */
    ResetHarness();
    /* Story chapter with Danger+Charge+Guide = 8 other rows -> Clear is ENABLED (9 rows total). */
    sBattleMapKind = BATTLEMAP_KIND_STORY;
    sGuideLocked = 0;
    sBlueDelegateAvailable = 1;
    CHECK(MapMenu_IsDebugWinChapterAvailable(NULL, 0) == MENU_ENABLED);

    /* Skirmish with Danger+Charge+Guide = 9 other rows -> Clear yields (MENU_NOTSHOWN). */
    sBattleMapKind = BATTLEMAP_KIND_SKIRMISH;
    CHECK(MapMenu_IsDebugWinChapterAvailable(NULL, 0) == MENU_NOTSHOWN);

    /* Skirmish with Guide locked = 8 other rows -> Clear is ENABLED (9 rows total). */
    sGuideLocked = 1;
    CHECK(MapMenu_IsDebugWinChapterAvailable(NULL, 0) == MENU_ENABLED);

    /* Dungeon (Ruins 0x2E, Records enabled, Status always visible in gMapMenuItems):
     * even with only Danger enabled (Charge hidden) + Guide unlocked, 9 other rows
     * are already visible (Danger, Unit, Status, Guide, Records, Options, Retreat,
     * Suspend, End), so Clear must yield (MENU_NOTSHOWN) to avoid a 10-row clip. */
    sBattleMapKind = BATTLEMAP_KIND_DUNGEON;
    gPlaySt.chapterIndex = 0x2E;
    sGuideLocked = 0;
    sBlueDelegateAvailable = 0;
    CHECK(MapMenu_IsDebugWinChapterAvailable(NULL, 0) == MENU_NOTSHOWN);

    /* With Guide locked on Ruins 0x2E and only Danger enabled, 8 other rows -> ENABLED. */
    sGuideLocked = 1;
    CHECK(MapMenu_IsDebugWinChapterAvailable(NULL, 0) == MENU_ENABLED);

    /* Map Menu command triggers victory with MAP_MENU origin and closes menu. */
    ResetHarness();
    gPlaySt.chapterIndex = 5;
    ret = MapMenu_DebugWinChapterCommand(NULL, NULL);
    CHECK(ret == (MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR));
    CHECK(sCallEndEventCount == 1);
    CHECK(sFlags[EVFLAG_WIN] == 1);
    CHECK(gDebugToolsWinChapterProbe.triggerCount == 1);
    CHECK(gDebugToolsWinChapterProbe.lastChapterIndex == 5);
    CHECK(gDebugToolsWinChapterProbe.lastTriggerOrigin == DEBUGTOOLS_WIN_ORIGIN_MAP_MENU);

    puts("DEBUGTOOLS_WIN_HOST_TEST: PASS");
    return 0;
}
