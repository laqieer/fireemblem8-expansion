#include "global.h"

#include "bmunit.h"
#include "eventinfo.h"
#include "constants/chapters.h"
#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"

void GradoNative_StartAvailableTileEvent(s8 x, s8 y);

#define ResetPermanentFlags GradoNative_ResetPermanentFlags
#define IsCharacterForceDeployed_ GradoNative_IsCharacterForceDeployed_
#define DisplayDefeatTalkForPid GradoNative_DisplayDefeatTalkForPid
#define StartAvailableTileEvent GradoNative_StartAvailableTileEvent
#include "../../../src/eventinfo.c"
#undef ResetPermanentFlags
#undef IsCharacterForceDeployed_
#undef DisplayDefeatTalkForPid
#undef StartAvailableTileEvent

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

/* Dispatch project-owned scripted chest EventScrs instead of stock weighted-loot interpretation. */
void StartAvailableTileEvent(s8 x, s8 y)
{
    const EventScr * scripted = NULL;
    u16 flag = 0;

    if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH05)
    {
        if (x == 8 && y == 2)       { scripted = EventScr_GradoCh05_OpenLyonBox;     flag = EVFLAG_TMP(24); }
        else if (x == 13 && y == 1) { scripted = EventScr_GradoCh05_OpenChestElfire; flag = EVFLAG_TMP(25); }
        else if (x == 13 && y == 10){ scripted = EventScr_GradoCh05_OpenChestGold;   flag = EVFLAG_TMP(26); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH05X)
    {
        if (x == 3 && y == 2)       { scripted = EventScr_GradoCh05x_LetterA;        flag = EVFLAG_TMP(20); }
        else if (x == 10 && y == 9) { scripted = EventScr_GradoCh05x_OpenChest;      flag = EVFLAG_TMP(23); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH08)
    {
        if (x == 16 && y == 3)      { scripted = EventScr_GradoCh08_OpenChest;       flag = EVFLAG_TMP(23); }
    }

    if (scripted != NULL)
    {
        if (!CheckFlag(flag))
        {
            SetFlag(flag);
            CallEvent((const u16 *)scripted, EV_EXEC_CUTSCENE);
        }
        return;
    }

    GradoNative_StartAvailableTileEvent(x, y);
}
