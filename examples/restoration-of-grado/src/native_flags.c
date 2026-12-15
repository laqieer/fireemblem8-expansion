#include "global.h"

#include "bmunit.h"
#include "eventinfo.h"
#include "constants/chapters.h"
#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"

void GradoNative_StartAvailableTileEvent(s8 x, s8 y);
void GradoNative_StartAvailableChestTileEvent(s8 x, s8 y);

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
}

/* Weak no-op default keeps FE8_PROJECT_PROFILE=reference free of gameplay EventScr symbols;
 * gameplay profiles link ch05_events.c, which supplies the strong scripted-chest dispatcher. */
__attribute__((weak, noinline))
bool Grado_TryDispatchScriptedChest(s8 x, s8 y)
{
    (void)x;
    (void)y;
    return FALSE;
}

/* Dispatch project-owned scripted chest EventScrs instead of stock weighted-loot interpretation. */
void StartAvailableTileEvent(s8 x, s8 y)
{
    if (Grado_TryDispatchScriptedChest(x, y))
        return;

    GradoNative_StartAvailableTileEvent(x, y);
}

void StartAvailableChestTileEvent(s8 x, s8 y)
{
    if (!IsThereClosedChestAt(x, y))
        return;

    if (Grado_TryDispatchScriptedChest(x, y))
        return;

    GradoNative_StartAvailableChestTileEvent(x, y);
}
