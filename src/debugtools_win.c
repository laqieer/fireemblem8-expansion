#include "global.h"

#ifndef FE8_ARCHIVAL_BUILD
#include "proc.h"
#include "uimenu.h"
#include "bm.h"
#include "bmunit.h"
#include "bmmap.h"
#include "bmudisp.h"
#include "mu.h"
#include "player_interface.h"
#include "playerphase.h"
#include "chapterdata.h"
#include "worldmap.h"
#include "event.h"
#include "eventinfo.h"
#include "expansion_debugtools.h"
#include "debugtools_internal.h"
#include "constants/event-flags.h"

/*
 * Issue #714 -- One-click debug chapter victory trigger.
 *
 * Shared core used by both the debug Map Menu entry ("Clear" / "过关")
 * and Debug Tools Hub Built-in Action #13 ("Clear Chapter" / "直接过关").
 * Physically compiled out in MODERN_CONFIG=release and archival builds.
 */

#if FE8_EXPANSION_DEBUGTOOLS_ENABLED

SECTION("debugtools_contributor_data") struct DebugToolsWinChapterProbe
    gDebugToolsWinChapterProbe = {0};

__attribute__((weak)) int DebugTools_PrepareChapterVictory(int chapterIndex)
{
    (void)chapterIndex;
    return 0;
}

int DebugTools_CanTriggerChapterVictory(void)
{
    const struct ChapterEventGroup* evGroup;

    if (gBmSt.gameStateBits & (BM_FLAG_PREPSCREEN | BM_FLAG_LINKARENA))
        return 0;

    if (gPlaySt.faction != FACTION_BLUE)
        return 0;

    if (EventEngineExists())
        return 0;

    if (Proc_Find(gProc_BMapMain) == NULL
        || Proc_Find(gProcScr_PlayerPhase) == NULL)
        return 0;

    if (GetBattleMapKind() != BATTLEMAP_KIND_SKIRMISH)
    {
        evGroup = GetChapterEventDataPointer(gPlaySt.chapterIndex);
        if (evGroup == NULL || evGroup->endingSceneEvents == NULL)
            return 0;
    }

    return 1;
}

int DebugTools_TriggerChapterVictoryFromOrigin(enum DebugToolsWinOrigin origin)
{
    ProcPtr playerPhase;

    if (!DebugTools_CanTriggerChapterVictory())
    {
        gDebugToolsWinChapterProbe.rejectCount++;
        return 0;
    }

    EndPlayerPhaseSideWindows();
    EndAllMus();
    RefreshEntityBmMaps();
    RenderBmMap();
    RefreshUnitSprites();

    if (DebugTools_PrepareChapterVictory((int)(u8)gPlaySt.chapterIndex))
        gDebugToolsWinChapterProbe.prepareHookCount++;

    SetFlag(EVFLAG_WIN);
    SetFlag(EVFLAG_HIDE_BLINKING_ICON);
    CallEndEvent();

    playerPhase = Proc_Find(gProcScr_PlayerPhase);
    if (playerPhase != NULL)
        Proc_Goto(playerPhase, 8);

    gDebugToolsWinChapterProbe.triggerCount++;
    gDebugToolsWinChapterProbe.lastChapterIndex = (u8)gPlaySt.chapterIndex;
    gDebugToolsWinChapterProbe.lastBattleMapKind = (u8)GetBattleMapKind();
    gDebugToolsWinChapterProbe.lastTriggerOrigin = (u32)origin;
    return 1;
}

int DebugTools_TriggerChapterVictory(void)
{
    return DebugTools_TriggerChapterVictoryFromOrigin(
        DEBUGTOOLS_WIN_ORIGIN_DIRECT);
}

static u8 DebugToolsWin_ActionSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)menu;
    (void)item;

    if (!DebugTools_CanTriggerChapterVictory())
    {
        gDebugToolsWinChapterProbe.rejectCount++;
        return MENU_ACT_SND6B;
    }

    DebugTools_QueueChapterVictory();
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

void DebugTools_RegisterWinChapterAction(void)
{
    static const struct DebugToolsAction sWinChapterAction =
    {
        13,
        "Clear Chapter",
        DebugToolsWin_ActionSelected,
    };

    DebugTools_RegisterBuiltinAction(&sWinChapterAction);
}

#endif /* FE8_EXPANSION_DEBUGTOOLS_ENABLED */

#endif /* !FE8_ARCHIVAL_BUILD */
