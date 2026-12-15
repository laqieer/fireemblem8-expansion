#include "global.h"

#include "bmunit.h"
#include "eventinfo.h"
#include "constants/chapters.h"
#include "constants/event-flags.h"
#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"

extern CONST_DATA EventScr EventScr_GradoCh04_OpenChest[] __attribute__((weak));
void GradoNative_StartAvailableTileEvent(s8 x, s8 y);

#define ResetPermanentFlags GradoNative_ResetPermanentFlags
#define IsCharacterForceDeployed_ GradoNative_IsCharacterForceDeployed_
#define DisplayDefeatTalkForPid GradoNative_DisplayDefeatTalkForPid
#define StartAvailableTileEvent GradoNative_StartAvailableTileEvent
#define StartAvailableChestTileEvent GradoNative_StartAvailableChestTileEvent
#include "../../../src/eventinfo.c"
#undef ResetPermanentFlags
#undef IsCharacterForceDeployed_
#undef DisplayDefeatTalkForPid
#undef StartAvailableTileEvent
#undef StartAvailableChestTileEvent

void ResetPermanentFlags(void)
{
    GradoNative_ResetPermanentFlags();
    SetFlag(GRADO_INTERNAL_GUIDE_TRUTH);
}

bool IsCharacterForceDeployed_(u16 pid)
{
    u16 retired = 0;

    if (pid == GRADO_CHAR_AMELIA)
        return true;

    if (gPlaySt.chapterIndex == CHAPTER_L_PROLOGUE)
    {
        if (pid == GRADO_CHAR_DUESSEL || pid == GRADO_CHAR_NATASHA)
            return true;
        return false;
    }

    if (gPlaySt.chapterIndex == CHAPTER_L_2)
    {
        if (pid == GRADO_CHAR_DUESSEL)
        {
            if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_2, &retired)
                == GRADO_STATE_VALUE_VALID && retired == 0)
                return true;
            return false;
        }
        return false;
    }

    if (gPlaySt.chapterIndex == CHAPTER_L_3)
    {
        if (pid == GRADO_CHAR_CORMAG)
        {
            if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_CORMAG, CHAPTER_L_3, &retired)
                == GRADO_STATE_VALUE_VALID && retired == 0)
                return true;
            return false;
        }
        return false;
    }

    return false;
}

void DisplayDefeatTalkForPid(u8 pid)
{
    GradoNative_DisplayDefeatTalkForPid(pid);

    if (pid == GRADO_CHAR_DUESSEL)
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_DUESSEL, gPlaySt.chapterIndex, 1);
    else if (pid == GRADO_CHAR_NATASHA)
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_NATASHA, gPlaySt.chapterIndex, 1);
    else if (pid == GRADO_CHAR_KNOLL)
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, gPlaySt.chapterIndex, 1);
    else if (pid == GRADO_CHAR_CORMAG)
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, gPlaySt.chapterIndex, 1);
    else if (pid == GRADO_CHAR_BALDRIC && gPlaySt.chapterIndex == CHAPTER_L_3)
        GradoState_WriteSymbol(GRADO_FLAG_CH03_BALDRIC_GONE, CHAPTER_L_3, 1);
}

void StartAvailableTileEvent(s8 x, s8 y)
{
    const EventScr * ch04ChestScr = EventScr_GradoCh04_OpenChest;

    if (gPlaySt.chapterIndex == CHAPTER_L_4
        && x == 14
        && y == 3
        && GetBattleMapKind() != BATTLEMAP_KIND_SKIRMISH
        && ch04ChestScr != NULL
        && !CheckFlag(EVFLAG_TMP(27)))
    {
        ClearActiveEventRegistry();
        SetFlag(EVFLAG_TMP(27));
        RegisterEventActivation((u32)(uintptr_t)ch04ChestScr, EVFLAG_TMP(27));
        CallEvent((const u16 *)ch04ChestScr, EV_EXEC_CUTSCENE);
        return;
    }

    GradoNative_StartAvailableTileEvent(x, y);
}

void StartAvailableChestTileEvent(s8 x, s8 y)
{
    if (IsThereClosedChestAt(x, y))
        StartAvailableTileEvent(x, y);
}
