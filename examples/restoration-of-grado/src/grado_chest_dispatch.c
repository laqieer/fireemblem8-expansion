#include "global.h"

#include "bm.h"
#include "bmtrick.h"
#include "event.h"
#include "eventinfo.h"
#include "worldmap.h"
#include "constants/chapters.h"
#include "constants/event-flags.h"
#include "../include/grado_roster.h"

/* Gameplay-only scripted chest dispatcher (excluded from the stock-chapter reference profile). */
bool Grado_TryDispatchScriptedChest(s8 x, s8 y)
{
    const EventScr * scripted = NULL;
    u16 flag = 0;

    if (GetBattleMapKind() == BATTLEMAP_KIND_SKIRMISH)
        return false;

    if (gPlaySt.chapterIndex == CHAPTER_L_2)
    {
        if (x == 14 && y == 5)      { scripted = EventScr_GradoCh02_OpenChest;       flag = EVFLAG_TMP(21); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH05)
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
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH10)
    {
        if (x == 2 && y == 1)       { scripted = EventScr_GradoCh10_ChestRing;       flag = EVFLAG_TMP(24); }
        else if (x == 14 && y == 1) { scripted = EventScr_GradoCh10_ChestGold;       flag = EVFLAG_TMP(25); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH12)
    {
        if (x == 2 && y == 2)       { scripted = EventScr_GradoCh12_ChestWhip;       flag = EVFLAG_TMP(24); }
        else if (x == 15 && y == 2) { scripted = EventScr_GradoCh12_ChestSeal;       flag = EVFLAG_TMP(27); }
        else if (x == 15 && y == 10){ scripted = EventScr_GradoCh12_ChestGold;       flag = EVFLAG_TMP(28); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH14)
    {
        if (x == 15 && y == 2)      { scripted = EventScr_GradoCh14_ChestOceanSeal;  flag = EVFLAG_TMP(21); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH15)
    {
        if (x == 14 && y == 2)      { scripted = EventScr_GradoCh15_ChestPhysic;     flag = EVFLAG_TMP(21); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH16)
    {
        if (x == 16 && y == 10)     { scripted = EventScr_GradoCh16_ChestVault;      flag = EVFLAG_TMP(21); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH17)
    {
        if (x == 3 && y == 2)       { scripted = EventScr_GradoCh17_ChestGarm;       flag = EVFLAG_TMP(21); }
        else if (x == 16 && y == 2) { scripted = EventScr_GradoCh17_ChestGleipnir;   flag = EVFLAG_TMP(22); }
        else if (x == 16 && y == 11){ scripted = EventScr_GradoCh17_ChestRelic;      flag = EVFLAG_TMP(23); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH18X)
    {
        if (x == 9 && y == 10)      { scripted = EventScr_GradoCh18x_Chest;          flag = EVFLAG_TMP(25); }
    }

    if (scripted == NULL)
        return false;

    if (!CheckFlag(flag))
    {
        int cid = GetMapChangeIdAt(x, y);
        SetFlag(flag);
        if (cid >= 0)
            CallTileChangeEvent((u16)cid);
        CallEvent((const u16 *)scripted, EV_EXEC_CUTSCENE);
    }
    return true;
}
