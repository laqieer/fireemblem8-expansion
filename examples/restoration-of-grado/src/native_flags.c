#include "global.h"

#include "bmunit.h"
#include "eventinfo.h"
#ifndef FE8_ARCHIVAL_BUILD
#include "expansion_debugtools.h"
#endif
#include "constants/chapters.h"
#include "constants/event-flags.h"
#include "constants/terrains.h"
#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"

extern CONST_DATA EventScr EventScr_GradoCh01_VisitV1[] __attribute__((weak));
extern CONST_DATA EventScr EventScr_GradoCh01_VisitV2[] __attribute__((weak));
extern CONST_DATA EventScr EventScr_GradoCh01_VisitHouse[] __attribute__((weak));
extern CONST_DATA EventScr EventScr_GradoCh04_VisitVillage[] __attribute__((weak));
extern CONST_DATA EventScr EventScr_GradoCh04_OpenChest[] __attribute__((weak));
extern int GradoCh04_IsEvacuationComplete(void) __attribute__((weak));
void GradoNative_StartAvailableTileEvent(s8 x, s8 y);
void GradoNative_StartAvailableChestTileEvent(s8 x, s8 y);

#define ResetPermanentFlags GradoNative_ResetPermanentFlags
#define IsCharacterForceDeployed_ GradoNative_IsCharacterForceDeployed_
#define DisplayDefeatTalkForPid GradoNative_DisplayDefeatTalkForPid
#define StartAvailableTileEvent GradoNative_StartAvailableTileEvent
#define StartAvailableChestTileEvent GradoNative_StartAvailableChestTileEvent
#define RunWaitEvents GradoNative_RunWaitEvents
#include "../../../src/eventinfo.c"
#undef ResetPermanentFlags
#undef IsCharacterForceDeployed_
#undef DisplayDefeatTalkForPid
#undef StartAvailableTileEvent
#undef StartAvailableChestTileEvent
#undef RunWaitEvents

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

static void Grado_TriggerTileChangeAt(s8 x, s8 y)
{
    int mapChangeId = GetMapChangeIdAt(x, y);

    if (mapChangeId >= 0)
        CallTileChangeEvent((u16)mapChangeId);
}

static void Grado_RunVillageVisit(s8 x, s8 y, const EventScr * scr, u16 flag, bool closeVillage)
{
    if (gBmMapTerrain == NULL || gBmMapTerrain[y][x] != TERRAIN_VILLAGE_REGULAR)
        return;

    if (gActiveUnit != NULL && gActiveUnit->pCharacterData != NULL)
        gBmMapUnit[y][x] = gActiveUnit->pCharacterData->number;

    ClearActiveEventRegistry();
    if (closeVillage && flag != 0)
        SetFlag(flag);
    RegisterEventActivation((u32)(uintptr_t)scr, closeVillage ? flag : 0);
    CallEvent((const u16 *)scr, EV_EXEC_CUTSCENE);

    if (closeVillage)
        Grado_TriggerTileChangeAt(x, y);
}

static void Grado_RunVillagePillage(s8 x, s8 y, u16 flag)
{
    if (CheckFlag(flag))
        return;

    if (gBmMapTerrain != NULL && gBmMapTerrain[y + 1][x] != TERRAIN_VILLAGE_REGULAR)
        return;

    SetFlag(flag);
    Grado_TriggerTileChangeAt(x, y);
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

void StartAvailableTileEvent(s8 x, s8 y)
{
    const EventScr * ch01V1Scr = EventScr_GradoCh01_VisitV1;
    const EventScr * ch01V2Scr = EventScr_GradoCh01_VisitV2;
    const EventScr * ch01HouseScr = EventScr_GradoCh01_VisitHouse;
    const EventScr * ch04VillageScr = EventScr_GradoCh04_VisitVillage;
    const EventScr * ch04ChestScr = EventScr_GradoCh04_OpenChest;

    if (Grado_TryDispatchScriptedChest(x, y))
        return;

    if (GetBattleMapKind() != BATTLEMAP_KIND_SKIRMISH)
    {
        if (gPlaySt.chapterIndex == CHAPTER_L_1)
        {
            if (x == 5 && y == 4 && ch01V1Scr != NULL)
            {
                if (!CheckFlag(EVFLAG_TMP(20)))
                    Grado_RunVillageVisit(x, y, ch01V1Scr, EVFLAG_TMP(20), true);
                return;
            }
            if (x == 5 && y == 3 && ch01V1Scr != NULL)
            {
                Grado_RunVillagePillage(x, y, EVFLAG_TMP(20));
                return;
            }
            if (x == 11 && y == 7 && ch01V2Scr != NULL)
            {
                if (!CheckFlag(EVFLAG_TMP(21)))
                {
                    /* Keep Village 2 open if a non-Amelia unit visits first so Amelia
                     * can still return to recruit Reva (unless a brigand pillages it). */
                    bool isAmelia = (gActiveUnit != NULL
                        && gActiveUnit->pCharacterData != NULL
                        && gActiveUnit->pCharacterData->number == GRADO_CHAR_AMELIA);
                    Grado_RunVillageVisit(x, y, ch01V2Scr, EVFLAG_TMP(21), isAmelia);
                }
                return;
            }
            if (x == 11 && y == 6 && ch01V2Scr != NULL)
            {
                Grado_RunVillagePillage(x, y, EVFLAG_TMP(21));
                return;
            }
            if (x == 8 && y == 5 && ch01HouseScr != NULL)
            {
                if (!CheckFlag(EVFLAG_TMP(22)))
                {
                    ClearActiveEventRegistry();
                    SetFlag(EVFLAG_TMP(22));
                    RegisterEventActivation((u32)(uintptr_t)ch01HouseScr, EVFLAG_TMP(22));
                    CallEvent((const u16 *)ch01HouseScr, EV_EXEC_CUTSCENE);
                }
                return;
            }
        }
        else if (gPlaySt.chapterIndex == CHAPTER_L_4)
        {
            if (x == 9 && y == 5 && ch04VillageScr != NULL)
            {
                if (!CheckFlag(EVFLAG_TMP(21)))
                    Grado_RunVillageVisit(x, y, ch04VillageScr, EVFLAG_TMP(21), true);
                return;
            }
            if (x == 9 && y == 4 && ch04VillageScr != NULL)
            {
                Grado_RunVillagePillage(x, y, EVFLAG_TMP(21));
                return;
            }
            if (x == 14 && y == 3 && ch04ChestScr != NULL)
            {
                if (!CheckFlag(EVFLAG_TMP(27)))
                {
                    ClearActiveEventRegistry();
                    SetFlag(EVFLAG_TMP(27));
                    RegisterEventActivation((u32)(uintptr_t)ch04ChestScr, EVFLAG_TMP(27));
                    CallEvent((const u16 *)ch04ChestScr, EV_EXEC_CUTSCENE);
                    Grado_TriggerTileChangeAt(x, y);
                }
                return;
            }
        }
    }

    GradoNative_StartAvailableTileEvent(x, y);
}

void StartAvailableChestTileEvent(s8 x, s8 y)
{
    if (Grado_TryDispatchScriptedChest(x, y))
        return;

    if (!IsThereClosedChestAt(x, y))
        return;

    if (GetBattleMapKind() != BATTLEMAP_KIND_SKIRMISH && gPlaySt.chapterIndex == CHAPTER_L_4)
    {
        StartAvailableTileEvent(x, y);
        return;
    }

    GradoNative_StartAvailableChestTileEvent(x, y);
}

void RunWaitEvents(void)
{
    int (*ch04EvacDone)(void) = GradoCh04_IsEvacuationComplete;

    if (ch04EvacDone != NULL && ch04EvacDone())
    {
        SetFlag(EVFLAG_WIN);
        CallEndEvent();
        return;
    }

    GradoNative_RunWaitEvents();
}

#if !defined(FE8_ARCHIVAL_BUILD) && defined(MODERN) && FE8_EXPANSION_DEBUGTOOLS_ENABLED
int DebugTools_PrepareChapterVictory(int chapterIndex)
{
    if (chapterIndex == GRADO_CHAPTER_CH11)
    {
        ClearFlag(EVFLAG_GAMEOVER);
        SetFlag(EVFLAG_TMP(22));
        GradoState_WriteSymbol(GRADO_FLAG_CH11_GRAIN_SAFE, GRADO_CHAPTER_CH11, 1);
        return 1;
    }

    if (chapterIndex == GRADO_CHAPTER_CH15)
    {
        ClearFlag(EVFLAG_GAMEOVER);
        GradoState_WriteSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, 1);
        return 1;
    }

    return 0;
}
#endif
