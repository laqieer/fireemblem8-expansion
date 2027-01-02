#include "global.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "agb_sram.h"
#include "bm.h"
#include "bmbattle.h"
#include "bmdifficulty.h"
#include "bmitem.h"
#include "bmmind.h"
#include "bmsave.h"
#include "chap_title.h"
#include "eventscript.h"
#include "expansion_config.h"
#include "fontgrp.h"
#include "hardware.h"
#include "worldmap.h"
#include "uimenu.h"
#include "bmmenu.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "event.h"
#include "eventinfo.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "EAstdlib.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"
#include "grado_host_roster.h"

struct PlaySt gPlaySt;
struct Unit gUnitArrayBlue[62];
struct Unit gUnitArrayRed[50];
struct Unit gUnitArrayGreen[20];
struct Unit gUnitArrayPurple[5];
struct Unit * gActiveUnit = NULL;
u32 gEventSlots[EVENT_SLOT_COUNT];
u8 gPermanentFlagBits[0x20];
u8 gChapterFlagBits[0x10];
struct ActionData gActionData;
struct BmSt gBmSt;
struct BattleUnit gBattleActor;
struct BattleUnit gBattleTarget;
CONST_DATA struct Unit * gUnitLookup[0x100] = { 0 };
CONST_DATA struct CharacterData gCharacterData[0x100] = { { 0 } };
CONST_DATA struct ClassData gClassData[0x100] = { { 0 } };
struct LCDControlBuffer gLCDControlBuffer;
u8 gGenericBuffer[0x2000];
struct GMapData gGMData;
struct Struct030017A0 gDungeonState;
struct ExtraMapInfo * gExtraMapInfo = NULL;
const void * gChapterDataAssetTable[0x100] = { 0 };
struct Font * gActiveFont = NULL;
struct Font gDefaultFont;
ChapTitle chap_title_data[0x50];

static struct CharacterData sTestCharData[0x100];
static struct ClassData sTestClassData[0x100];
static u8 sTestBmMapUnitRows[32][32];
static u8 * sTestBmMapUnitPtrs[32];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[32][32];
static u8 * sTestBmMapTerrainPtrs[32];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
struct Vec2 gBmMapSize = { 26, 20 };
static u8 sTestSram[CART_SRAM_SIZE];
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sTestGameClock = 24680;
static u32 sTestEventSlotCounter = 0u;
static const u16 * sLastCalledEvent = NULL;
static int sCallEventCount = 0;
static const u16 * sLastBattleEvent = NULL;
static char sLastTitleStr[64];
static int sBonusLevelCalls = 0;

/* Scripted menu driver so real StartMenu -> MenuItemDef.onSelected / onBPress callbacks execute! */
static int sMenuQueue[16];
static int sMenuQueueLen = 0;
static int sMenuQueuePos = 0;

static void QueueMenus(const int * actions, int n)
{
    int i;
    sMenuQueueLen = n;
    sMenuQueuePos = 0;
    for (i = 0; i < n; i++) sMenuQueue[i] = actions[i];
}

static void FailTest(const char * msg, int line)
{
    fprintf(stderr, "FAIL (line %d): %s\n", line, msg);
    exit(1);
}

#define EXPECT(cond) \
    do { \
        if (!(cond)) \
            FailTest(#cond, __LINE__); \
    } while (0)

extern int GradoChapterTitle_RenderToBuffer(u32 * dst64Tiles, u32 titleId);
extern void DisplayDefeatTalkForPid(u8 pid);
extern bool CheckBattleDefeatTalk(u8 pid);
extern void StartAvailableTileEvent(s8 x, s8 y);
extern void StartAvailableChestTileEvent(s8 x, s8 y);
static int HostDispatchEventList(const EventListScr * list)
{
    const EventListScr * p = list;
    int fired = 0;

    while (p != NULL)
    {
        u16 cmdId = (u16)(p[0] & 0xFFFFu);
        u16 entFlag = (u16)((p[0] >> 16) & 0xFFFFu);
        if (cmdId == EVT_LIST_CMD_END)
            break;

        if (!CheckFlag(entFlag))
        {
            int matched = 0;
            u32 arg = (u32)p[2];
            if (cmdId == EVT_LIST_CMD_FLAG)
            {
                if (arg == 0 || arg == 100 || CheckFlag((int)arg) == 1)
                    matched = 1;
            }
            else if (cmdId == EVT_LIST_CMD_TURN)
            {
                int turn = (int)(arg & 0xFFu);
                int maxTurn = (int)((arg >> 8) & 0xFFu);
                int faction = (int)((arg >> 16) & 0xFFFFu);
                if (maxTurn == 0) maxTurn = turn;
                else if (maxTurn == 0xFF) maxTurn = 0x7FFFFFFF;
                if (turn <= gPlaySt.chapterTurnNumber && gPlaySt.chapterTurnNumber <= maxTurn && gPlaySt.faction == faction)
                    matched = 1;
            }
            else if (cmdId == EVT_LIST_CMD_AREA)
            {
                s8 x = gActiveUnit->xPos;
                s8 y = gActiveUnit->yPos;
                s8 x1 = (s8)(arg & 0xFFu);
                s8 y1 = (s8)((arg >> 8) & 0xFFu);
                s8 x2 = (s8)((arg >> 16) & 0xFFu);
                s8 y2 = (s8)((arg >> 24) & 0xFFu);
                if (((x1 <= x && x <= x2) || (x2 <= x && x <= x1))
                    && ((y1 <= y && y <= y2) || (y2 <= y && y <= y1)))
                    matched = 1;
            }
            else
            {
                fprintf(stderr, "Unsupported EventListScr cmd 0x%04X\n", cmdId);
                FailTest("unsupported EventListScr cmd", __LINE__);
            }

            if (matched && p[1] != 0)
            {
                /* Mirror StartEventFromInfo: SetFlag runs BEFORE CallEvent! */
                SetFlag(entFlag);
                if ((intptr_t)p[1] != EVENT_NOSCRIPT)
                    CallEvent((const u16 *)p[1], EV_EXEC_CUTSCENE);
                fired++;
            }
        }
        p += 3;
    }
    return fired;
}

static int HostRunWaitEvents(void)
{
    if (AreAnyEnemyUnitDead() == 0)
        SetFlag(EVFLAG_DEFEAT_ALL);
    else
        ClearFlag(EVFLAG_DEFEAT_ALL);

    return HostDispatchEventList(GetChapterEventDataPointer(gPlaySt.chapterIndex)->miscBasedEvents);
}

static int HostRunPhaseSwitchEvents(void)
{
    int type = GetROMChapterStruct(gPlaySt.chapterIndex)->goalWindowDataType;

    if ((type == GOAL_TYPE_DEFEAT_ALL || type == GOAL_TYPE_DEFEAT_BOSS) && AreAnyEnemyUnitDead() == 0)
    {
        SetFlag(EVFLAG_WIN);
        CallEndEvent();
        return 1;
    }

    return HostDispatchEventList(GetChapterEventDataPointer(gPlaySt.chapterIndex)->turnBasedEvents);
}

static int HostFindCharEvent(u8 pidA, u8 pidB, int trigger)
{
    const EventListScr * p = GetChapterEventDataPointer(gPlaySt.chapterIndex)->characterBasedEvents;
    while (p != NULL)
    {
        u16 cmdId = (u16)(p[0] & 0xFFFFu);
        u16 entFlag = (u16)((p[0] >> 16) & 0xFFFFu);
        if (cmdId == EVT_LIST_CMD_END)
            break;
        EXPECT(cmdId == EVT_LIST_CMD_CHAR);
        if (!CheckFlag(entFlag))
        {
            u32 arg = (u32)p[2];
            u8 ePidA = (u8)(arg & 0xFFu);
            u8 ePidB = (u8)((arg >> 8) & 0xFFu);
            if (((ePidA == pidA) || (ePidA == 0)) && ePidB == pidB)
            {
                if (trigger && p[1] != 0)
                {
                    SetFlag(entFlag);
                    if ((intptr_t)p[1] != EVENT_NOSCRIPT)
                        CallEvent((const u16 *)p[1], EV_EXEC_CUTSCENE);
                }
                return 1;
            }
        }
        p += 4;
    }
    return 0;
}

static int HostRunLocationEvent(s8 x, s8 y)
{
    const EventListScr * p = GetChapterEventDataPointer(gPlaySt.chapterIndex)->locationBasedEvents;
    while (p != NULL)
    {
        u16 cmdId = (u16)(p[0] & 0xFFFFu);
        u16 entFlag = (u16)((p[0] >> 16) & 0xFFFFu);
        if (cmdId == EVT_LIST_CMD_END)
            break;
        if (!CheckFlag(entFlag))
        {
            u32 arg = (u32)p[2];
            s8 ex = (s8)(arg & 0xFFu);
            s8 ey = (s8)((arg >> 8) & 0xFFu);
            if (ex == x && ey == y && p[1] != 0)
            {
                SetFlag(entFlag);
                if ((intptr_t)p[1] != EVENT_NOSCRIPT)
                    CallEvent((const u16 *)p[1], EV_EXEC_CUTSCENE);
                return 1;
            }
        }
        p += 3;
    }
    return 0;
}

static void ResetTestWorld(u8 chapterIndex, u8 chapterStateBits, u8 controller)
{
    int i, y;

    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&gGMData, 0, sizeof(gGMData));
    memset(sTestCharData, 0, sizeof(sTestCharData));
    memset(sTestClassData, 0, sizeof(sTestClassData));
    gActiveUnit = NULL;
    sLastCalledEvent = NULL;
    sCallEventCount = 0;
    sLastBattleEvent = NULL;
    sBonusLevelCalls = 0;
    sMenuQueueLen = 0;
    sMenuQueuePos = 0;

    for (y = 0; y < 32; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
        memset(sTestBmMapUnitRows[y], 0, sizeof(sTestBmMapUnitRows[y]));
        memset(sTestBmMapTerrainRows[y], 1, sizeof(sTestBmMapTerrainRows[y]));
    }
    for (i = 0; i < 0x100; i++)
    {
        sTestCharData[i].number = (u8)i;
        sTestClassData[i].number = (u8)i;
    }
    InitGradoHostRoster(sTestCharData, sTestClassData);
    sTestCharData[GRADO_CHAR_AMELIA].attributes = CA_FEMALE | CA_LORD;
    InitUnits();

    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterStateBits = chapterStateBits;
    gPlaySt.config.controller = controller;
    gPlaySt.partyGoldAmount = 1000;
    ResetPermanentFlags();
}

struct Unit * GetUnit(int id)
{
    if (id <= 0 || id >= 0x100) return NULL;
    if (id < FACTION_GREEN) { int idx = id - 1; return (idx >= 0 && idx < 62) ? &gUnitArrayBlue[idx] : NULL; }
    if (id < FACTION_RED) { int idx = id - FACTION_GREEN - 1; return (idx >= 0 && idx < 20) ? &gUnitArrayGreen[idx] : NULL; }
    if (id < FACTION_PURPLE) { int idx = id - FACTION_RED - 1; return (idx >= 0 && idx < 50) ? &gUnitArrayRed[idx] : NULL; }
    return NULL;
}

struct Unit * GetUnitFromCharId(int charId)
{
    int i;
    for (i = 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && u->pCharacterData->number == charId)
            return u;
    }
    return NULL;
}

static struct Unit * AllocUnitForFaction(int faction)
{
    int start = faction + 1;
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    int i;
    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData == NULL)
        {
            memset(u, 0, sizeof(*u));
            u->index = (u8)i;
            u->pClassData = &sTestClassData[0];
            return u;
        }
    }
    return NULL;
}

void ClearUnit(struct Unit * unit)
{
    if (unit != NULL)
    {
        u8 idx = unit->index;
        memset(unit, 0, sizeof(*unit));
        unit->index = idx;
        unit->pClassData = &sTestClassData[0];
    }
}

void UnitChangeFaction(struct Unit * unit, int faction)
{
    struct Unit copy;
    struct Unit * dst;
    if (unit == NULL || unit->pCharacterData == NULL || UNIT_FACTION(unit) == faction) return;
    copy = *unit;
    ClearUnit(unit);
    dst = AllocUnitForFaction(faction);
    EXPECT(dst != NULL);
    copy.index = dst->index;
    *dst = copy;
}

struct Unit * LoadUnit(const struct UnitDefinition * d)
{
    int faction, k;
    struct Unit * u;
    if (d == NULL || d->charIndex == 0)
        return NULL;
    faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN : FACTION_RED;
    u = (faction == FACTION_BLUE) ? GetUnitFromCharId(d->charIndex) : NULL;
    if (u == NULL) u = AllocUnitForFaction(faction);
    EXPECT(u != NULL);
    u->pCharacterData = &sTestCharData[d->charIndex];
    u->pClassData = &sTestClassData[d->classIndex];
    u->level = d->level;
    u->maxHP = 28; u->curHP = 28; u->pow = 10;
    u->xPos = d->xPosition; u->yPos = d->yPosition;
    u->ai1 = d->ai[0]; u->ai2 = d->ai[1];
    for (k = 0; k < 8; k++)
    {
        u->ranks[k] = u->pClassData->baseRanks[k];
        if (u->pCharacterData->baseRanks[k] != 0)
            u->ranks[k] = u->pCharacterData->baseRanks[k];
    }
    for (k = 0; k < 4; k++) u->items[k] = d->items[k];
    u->items[4] = 0;
    u->state &= ~(US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE);
    return u;
}

int LoadUnits(const struct UnitDefinition * defs)
{
    int idx = 0;
    if (defs == NULL) return 0;
    while (defs[idx].charIndex != 0)
    {
        LoadUnit(&defs[idx]);
        idx++;
    }
    return idx;
}

void UnitApplyBonusLevels(struct Unit * unit, int levelCount)
{
    if (unit != NULL && levelCount != 0) { sBonusLevelCalls++; unit->pow = (s8)(unit->pow + levelCount); }
}

bool UnitAddItem(struct Unit * unit, int item)
{
    int i;
    if (unit == NULL) return FALSE;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if (unit->items[i] == 0) { unit->items[i] = (u16)item; return TRUE; }
    return FALSE;
}
int MakeNewItem(int item) { return item & 0xFF; }

static int CountCharInFaction(int faction, int charId)
{
    int s = faction + 1, e = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    int i, c = 0;
    for (i = s; i < e; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && !(u->state & US_DEAD) && u->pCharacterData->number == charId) c++;
    }
    return c;
}

static int HasRedUnitAt(u8 charId, u8 classId, s8 x, s8 y)
{
    int i;
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD)
            && u->pCharacterData->number == charId
            && u->pClassData != NULL && u->pClassData->number == classId
            && u->xPos == x && u->yPos == y)
            return 1;
    }
    return 0;
}

bool8 HasConvoyAccess(void) { return TRUE; }
u8 MenuAlwaysEnabled(const struct MenuItemDef * d, int n) { (void)d; (void)n; return MENU_ENABLED; }

/* Real MenuDef callback executor: negative entry calls onBPress, >=0 selects menuItems[idx].onSelected! */
struct MenuProc * StartMenu(const struct MenuDef * d, ProcPtr p)
{
    (void)p;
    if (d != NULL && sMenuQueuePos < sMenuQueueLen)
    {
        int act = sMenuQueue[sMenuQueuePos++];
        if (act < 0)
        {
            if (d->onBPress != NULL) d->onBPress(NULL, NULL);
        }
        else if (d->menuItems[act].onSelected != NULL)
        {
            d->menuItems[act].onSelected(NULL, NULL);
        }
    }
    return NULL;
}

/* Production EventScr bytecode interpreter for EVBIT_MODIFY, SVAL, ASMC, BEQ, BNE, GOTO, LABEL, CALL, TEXTSHOW, TEXTEND, REMA, MNC2, MNC4!
 * Models real Event1D_WaitForLockTalk (EV_CMD_ENDTEXT) clobbering gEventSlots[EVT_SLOT_C] and rejects unsupported opcodes! */
struct ExecTrace
{
    u16 textShown[32];
    int textCount;
    int textEndCount;
    int evbitModTrace[16];
    int evbitModCount;
    int nextChapter;
    int hitCredits;
};

static int CountTextShown(const struct ExecTrace * tr, u16 msgId)
{
    int i, count = 0;
    for (i = 0; i < tr->textCount; i++)
        if (tr->textShown[i] == msgId) count++;
    return count;
}

static const EventScr * FindLabel(const EventScr * base, u16 labelId)
{
    const EventScr * p = base;
    int guard = 0;
    while (guard++ < 1024)
    {
        u16 w0 = (u16)(p[0] & 0xFFFFu);
        u16 arg0 = (u16)((p[0] >> 16) & 0xFFFFu);
        u8 op = (u8)(w0 >> 8);
        u8 sz = (u8)((w0 >> 4) & 0xF);
        u8 sub = (u8)(w0 & 0xF);
        int words = (sz >= 2) ? (sz / 2) : 1;
        if (sz == 0) break;
        if (op == EV_CMD_LABEL && arg0 == labelId) return p + words;
        if (op == EV_CMD_END && sub == EVSUBCMD_ENDA) break;
        p += words;
    }
    return NULL;
}

static void RunEventScr(const EventScr * scr, struct ExecTrace * tr)
{
    const EventScr * base = scr;
    const EventScr * p = base;
    int steps = 0;
    while (steps++ < 512)
    {
        u16 w0 = (u16)(p[0] & 0xFFFFu);
        u16 arg0 = (u16)((p[0] >> 16) & 0xFFFFu);
        u8 op = (u8)(w0 >> 8);
        u8 sz = (u8)((w0 >> 4) & 0xF);
        u8 sub = (u8)(w0 & 0xF);
        int words = (sz >= 2) ? (sz / 2) : 1;
        EXPECT(sz != 0);
        if (op == EV_CMD_END && sub == EVSUBCMD_ENDA) break;
        else if (op == EV_CMD_LABEL)
        {
            p += words;
        }
        else if (op == EV_CMD_EVSET && (sub == EVSUBCMD_EVBIT_T || sub == EVSUBCMD_EVBIT_F))
        {
            p += words;
        }
        else if (op == EV_CMD_EVBITMODIFY)
        {
            if (tr->evbitModCount < 16) tr->evbitModTrace[tr->evbitModCount++] = (int)arg0;
            p += words;
        }
        else if (op == EV_CMD_SVAL)
        {
            if (arg0 < EVENT_SLOT_COUNT) gEventSlots[arg0] = (u32)p[1];
            p += words;
        }
        else if (op == EV_CMD_CALL)
        {
            const EventScr * target = (const EventScr *)(uintptr_t)p[1];
            EXPECT(target != NULL);
            RunEventScr(target, tr);
            p += words;
        }
        else if (op == EV_CMD_GOTO)
        {
            const EventScr * dst = FindLabel(base, arg0);
            EXPECT(dst != NULL);
            p = dst;
        }
        else if (op == EV_CMD_BRANCH && (sub == EVSUBCMD_BEQ || sub == EVSUBCMD_BNE))
        {
            u16 sA = (u16)(p[1] & 0xFFFFu);
            u16 sB = (u16)((p[1] >> 16) & 0xFFFFu);
            u32 vA = (sA < EVENT_SLOT_COUNT) ? gEventSlots[sA] : 0;
            u32 vB = (sB < EVENT_SLOT_COUNT) ? gEventSlots[sB] : 0;
            int take = (sub == EVSUBCMD_BEQ) ? (vA == vB) : (vA != vB);
            if (take) { const EventScr * dst = FindLabel(base, arg0); EXPECT(dst != NULL); p = dst; }
            else p += words;
        }
        else if (op == EV_CMD_ASMC)
        {
            void (*fn)(ProcPtr) = (void (*)(ProcPtr))(uintptr_t)p[1];
            EXPECT(fn != NULL);
            fn(NULL);
            p += words;
        }
        else if (op == EV_CMD_BGMCHANGE_12 || op == EV_CMD_FADE || op == EV_CMD_SETTEXTTYPE
                 || op == EV_CMD_SHOWBG || op == EV_CMD_CLEARSCREEN
                 || op == EV_CMD_CAMERACONTROL || op == EV_CMD_DISPLAYCURSOR || op == EV_CMD_STALL)
        {
            p += words;
        }
        else if (op == EV_CMD_CHECKSTATE && sub == EVSUBCMD_CHECK_EXISTS)
        {
            gEventSlots[EVT_SLOT_C] = (GetUnitFromCharId((int)arg0) != NULL) ? 1u : 0u;
            p += words;
        }
        else if (op == EV_CMD_CHANGESTATE && sub == EVSUBCMD_DISA)
        {
            struct Unit * u = GetUnitFromCharId((int)arg0);
            if (u != NULL)
                ClearUnit(u);
            p += words;
        }
        else if (op == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            if (tr->textCount < 32) tr->textShown[tr->textCount++] = arg0;
            p += words;
        }
        else if (op == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_REMA)
        {
            p += words;
        }
        else if (op == EV_CMD_ENDTEXT)
        {
            /* Real Event1D_WaitForLockTalk overwrites gEventSlots[0xC] with GetTalkChoiceResult() (0). */
            gEventSlots[EVT_SLOT_C] = 0;
            tr->textEndCount++;
            p += words;
        }
        else if (op == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTOMAIN)
        {
            s16 pid = (s16)arg0;
            struct Unit * tgt = (pid == CHAR_EVT_ACTIVE_UNIT) ? gActiveUnit : GetUnitFromCharId(pid);
            EXPECT(tgt != NULL && UNIT_FACTION(tgt) == FACTION_BLUE);
            gPlaySt.partyGoldAmount += gEventSlots[EVT_SLOT_3];
            p += words;
        }
        else if (op == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTO)
        {
            s16 pid = (s16)arg0;
            struct Unit * tgt = (pid == CHAR_EVT_ACTIVE_UNIT) ? gActiveUnit : GetUnitFromCharId(pid);
            EXPECT(tgt != NULL);
            EXPECT(UnitAddItem(tgt, MakeNewItem((int)gEventSlots[EVT_SLOT_3])));
            p += words;
        }
        else if (op == EV_CMD_CHANGECHAPTER && (sub == EVSUBCMD_MNC2 || sub == EVSUBCMD_MNC4))
        {
            if (sub == EVSUBCMD_MNC2) tr->nextChapter = (int)arg0;
            else tr->hitCredits = 1;
            p += words;
        }
        else
        {
            fprintf(stderr, "Unsupported EventScr opcode 0x%02X sub 0x%X (w0=0x%04X)\n", op, sub, w0);
            FailTest("unsupported EventScr opcode", __LINE__);
        }
    }
    EXPECT(steps < 512);
}

void StartArmoryScreen(struct Unit * u, const u16 * l, ProcPtr p) { (void)u; (void)l; (void)p; }
void CallEvent(const u16 * ev, u8 t) { (void)t; sCallEventCount++; sLastCalledEvent = ev; }
void SetEventId_08083D80(int eid) { SetFlag(eid); }
void StartBattleTalk(u16 m) { (void)m; }
void CallBattleQuoteEventInBattle(u16 m) { (void)m; }
void EventEngine_CreateBattle(const u16 * ev) { sLastBattleEvent = ev; }
u32 GetBattleMapKind(void) { return 0; }
void ExpansionBgm_Start(int s, struct MusicPlayerInfo * p) { (void)s; (void)p; }
void SetBlendConfig(u16 e, u8 a, u8 b, u8 y) { (void)e; (void)a; (void)b; (void)y; }
bool IsUnitMagicSealed(struct Unit * u) { (void)u; return FALSE; }
int GetUnitItemSlot(struct Unit * u, int i) { (void)u; (void)i; return -1; }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
static struct SMSHandle sTestSmsHandles[100];

void RefreshEntityBmMaps(void)
{
    int y, i;
    int maxX = (gBmMapSize.x > 0 && gBmMapSize.x <= 32) ? gBmMapSize.x : 32;
    int maxY = (gBmMapSize.y > 0 && gBmMapSize.y <= 32) ? gBmMapSize.y : 32;

    for (y = 0; y < 32; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        memset(sTestBmMapUnitRows[y], 0, sizeof(sTestBmMapUnitRows[y]));
    }
    for (i = 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL
            && (u->state & (US_DEAD | US_HIDDEN)) == 0
            && u->xPos >= 0 && u->xPos < maxX && u->yPos >= 0 && u->yPos < maxY)
        {
            sTestBmMapUnitRows[u->yPos][u->xPos] = u->index;
        }
    }
}

void RefreshUnitSprites(void)
{
    int i;
    int slot = 1;

    memset(sTestSmsHandles, 0, sizeof(sTestSmsHandles));
    for (i = 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL)
            continue;
        u->pMapSpriteHandle = NULL;
        if ((u->state & (US_HIDDEN | US_BIT9)) != 0)
            continue;
        if (u->xPos < 0 || u->yPos < 0 || u->xPos >= 20 || u->yPos >= 20)
            continue;
        if (gBmMapUnit == NULL || gBmMapUnit[u->yPos] == NULL || gBmMapUnit[u->yPos][u->xPos] == 0)
            continue;
        if (slot < 100)
        {
            struct SMSHandle * h = &sTestSmsHandles[slot++];
            h->xDisplay = (s16)(u->xPos * 16);
            h->yDisplay = (s16)(u->yPos * 16);
            h->config = 0;
            u->pMapSpriteHandle = h;
        }
    }
}

void SetCursorMapPosition(int x, int y) { gBmSt.playerCursor.x = (s16)x; gBmSt.playerCursor.y = (s16)y; }
void CpuSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void CpuFastSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void Decompress(void const * s, void * d) { (void)s; (void)d; }
char * GetStringFromIndex(int idx) { snprintf(sLastTitleStr, sizeof(sLastTitleStr), "M%04X", idx & 0xFFFF); return sLastTitleStr; }
void InitText(struct Text * th, int w) { memset(th, 0, sizeof(*th)); th->tile_width = (u8)w; }
int GetStringTextCenteredPos(int x, const char * s) { (void)x; (void)s; return 8; }
void Text_InsertDrawString(struct Text * th, int x, int c, const char * s) { (void)th; (void)x; (void)c; (void)s; }
void InitTextFont(struct Font * f, void * d, int c, int t) { memset(f, 0, sizeof(*f)); f->vramDest = d; f->chr_counter = (u16)c; f->tileref = (u16)t; }
void SetTextFont(struct Font * f) { gActiveFont = f; }
u16 gPaletteBuffer[0x200];
s8 sModifiedPalette;
int BattleEventEngineExists(void) { return 0; }
void CopyToPaletteBuffer(const void * s, int b, int sz) { (void)s; (void)b; (void)sz; }
struct ActiveEventRegistry gActiveEventRegistry;
void RefreshAllies(void) {}
int GetConvoyItemSlot(int item) { (void)item; return -1; }
int GetItemIndex(int item) { return item & 0xFF; }
int GetMapChangeIdAt(int x, int y) { (void)x; (void)y; return -1; }
void CallTileChangeEvent(u16 id) { (void)id; }
int NextRN_100(void) { return 50; }
int GetUnitLuck(struct Unit * unit) { return unit != NULL ? (int)unit->lck : 0; }
void CallChestOpeningEvent(u16 id, u16 item) { (void)id; (void)item; }
void StartArmoryScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
void StartVendorScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
void StartSecretShopScreenOrphaned(struct Unit * u, const u16 * l) { (void)u; (void)l; }
CONST_DATA EventScr EventScr_GameOver[] = { 0 };
CONST_DATA EventListScr EventScr_CommonPrep[] = { 0 };
CONST_DATA EventListScr EventScr_SkirmishCommonEnd[] = { 0 };
void CallGameOverEvent(void) { CallEvent((const u16 *)EventScr_GameOver, 1); }
int AreAnyEnemyUnitDead(void)
{
    int i;
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD))
            return 1;
    }
    return 0;
}
u16 CountAvailableBlueUnits(void)
{
    int i;
    u16 c = 0;
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & (US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE)))
            c++;
    }
    return c;
}
const struct CharacterData * GetCharacterData(int id) { return (id > 0 && id < 0x100) ? &sTestCharData[id] : NULL; }
const struct ClassData * GetClassData(int id) { return (id > 0 && id < 0x100) ? &sTestClassData[id] : NULL; }
void InitUnits(void)
{
    int i;
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));
    for (i = 0; i < 62; i++) { gUnitArrayBlue[i].index = (u8)(i + 1); gUnitArrayBlue[i].pClassData = &sTestClassData[0]; }
    for (i = 0; i < 50; i++) { gUnitArrayRed[i].index = (u8)(FACTION_RED + i + 1); gUnitArrayRed[i].pClassData = &sTestClassData[0]; }
    for (i = 0; i < 20; i++) { gUnitArrayGreen[i].index = (u8)(FACTION_GREEN + i + 1); gUnitArrayGreen[i].pClassData = &sTestClassData[0]; }
    for (i = 0; i < 5; i++) { gUnitArrayPurple[i].index = (u8)(FACTION_PURPLE + i + 1); gUnitArrayPurple[i].pClassData = &sTestClassData[0]; }
}
int GetUnitMaxHp(struct Unit * u) { return (u != NULL && u->maxHP > 0) ? u->maxHP : 20; }
void SetUnitHp(struct Unit * u, int v) { if (u != NULL) u->curHP = (s8)v; }
u16 * GetConvoyItemArray(void) { return sTestConvoyItems; }
struct Trap * GetTrap(int id) { return &sTestTraps[id & 63]; }
int StringCompare(const char * a, const char * b) { return strcmp(a, b) == 0; }
u32 GetGameClock(void) { return (u32)sTestGameClock; }
void SetGameTime(int v) { sTestGameClock = v; }
void WritePidStats(void * d) { (void)d; }
void ReadPidStats(void * s) { (void)s; }
void WriteChapterStats(void * d) { (void)d; }
void ReadChapterStats(const void * s) { (void)s; }
void WriteWorldMapStuff(void * d, void * s) { (void)d; (void)s; }
void ReadWorldMapStuff(const void * s, void * d) { (void)s; (void)d; }
void StoreGMMonsterRnState(void * d) { (void)d; }
void LoadGMMonsterRnState(void * s) { (void)s; }
void StoreRNStateToActionStruct(void) {}
void LoadRNStateFromActionStruct(void) {}
void GetForceDisabledMenuItems(u8 l[MENU_OVERRIDE_MAX]) { memset(l, 0, MENU_OVERRIDE_MAX); }
void SetForceDisabledMenuItems(u8 l[MENU_OVERRIDE_MAX]) { (void)l; }
u32 GetEventSlotCounter(void) { return sTestEventSlotCounter; }
void SetEventSlotCounter(u32 v) { sTestEventSlotCounter = v; }
void ExpansionUiPrefs_ApplySaved(void) {}
static void Host_ReadSramFast(void const * s, void * d, u32 sz) { memcpy(d, s, sz); }
static u32 Host_VerifySramFast(void const * s, void * d, u32 sz) { return memcmp(s, d, sz) == 0 ? 0u : 1u; }
static u32 Host_VerifySramValueFast(void const * s, u8 v, u32 sz) { const u8 * p = (const u8 *)s; u32 i; for (i = 0; i < sz; i++) if (p[i] != v) return 1u; return 0u; }
void (*ReadSramFast)(void const *, void *, u32) = Host_ReadSramFast;
u32 (*VerifySramFast)(void const *, void *, u32) = Host_VerifySramFast;
u32 (*VerifySramValueFast)(void const *, u8, u32) = Host_VerifySramValueFast;
void SetSramFastFunc(void) { ReadSramFast = Host_ReadSramFast; VerifySramFast = Host_VerifySramFast; VerifySramValueFast = Host_VerifySramValueFast; }
void WriteSramFast(const u8 * s, u8 * d, u32 sz) { memcpy(d, s, sz); }
u32 WriteAndVerifySramFast(void const * s, void * d, u32 sz) { memcpy(d, s, sz); return 0u; }
u32 ComputeChecksum32(const u32 * b, int sz)
{
    const u16 * p = (const u16 *)b; u16 a = 0, x = 0; int i;
    for (i = 0; i + 1 < sz; i += 2) { a = (u16)(a + p[i / 2]); x = (u16)(x ^ p[i / 2]); }
    return (u32)a | ((u32)x << 16);
}
void * __wrap_SramOffsetToAddr(u16 o) { return (void *)(sTestSram + o); }
u16 __wrap_SramAddrToOffset(void * a) { return (u16)((u8 *)a - sTestSram); }

static void ResetTestSram(void)
{
    struct GlobalSaveInfo info;
    struct ExpansionSaveMeta meta;
    gSram = (struct SaveBlocks *)sTestSram;
    SetSramFastFunc();
    memset(sTestSram, 0, sizeof(sTestSram));
    gBoolSramWorking = true;
    memset(&info, 0, sizeof(info));
    memcpy(info.name, "AGB-FE9", 8);
    info.magic32 = SAVEMAGIC32;
    info.magic16 = SAVEMAGIC16;
    info.last_game_save_id = SAVE_ID_GAME0;
    WriteGlobalSaveInfo(&info);
    BuildCurrentExpansionSaveMeta(&meta);
    WriteAndVerifySramFast(&meta, &gSram->expansionSaveMeta, sizeof(meta));
}

/* TEST-CH17-MAIN: 5 fallen-general phantoms (verified identities, non-colliding portraits, A-rank weapons), deferred post-combat Roderich retreat, 3 chests (Garm/Gleipnir/Relic), Prayer Stele unlocking CH-18X */
static void RunTestCh17LastOfSix(void)
{
    u16 val = 0;
    u32 goldBefore;
    struct Unit * phValter;
    struct Unit * phSelena;
    struct Unit * phCaellach;
    struct Unit * phRiev;
    struct Unit * phGlen;

    ResetTestWorld(GRADO_CHAPTER_CH17, PLAY_FLAG_HARD, 1);
    ResetTestSram();
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH17) == &gGradoCh17Events);
    GradoCh17_InitOpeningState();
    EXPECT(sBonusLevelCalls > 0);

    /* Verify all 5 phantoms have matching Grado identities, non-colliding portraits, and A-rank weapon ranks */
    phValter   = GetUnitFromCharId(GRADO_CHAR_PHANTOM_VALTER);
    phSelena   = GetUnitFromCharId(GRADO_CHAR_PHANTOM_SELENA);
    phCaellach = GetUnitFromCharId(GRADO_CHAR_PHANTOM_CAELLACH);
    phRiev     = GetUnitFromCharId(GRADO_CHAR_PHANTOM_RIEV);
    phGlen     = GetUnitFromCharId(GRADO_CHAR_PHANTOM_GLEN);
    EXPECT(phValter != NULL && phSelena != NULL && phCaellach != NULL && phRiev != NULL && phGlen != NULL);
    EXPECT(phValter->pCharacterData->nameTextId == GRADO_MSG_UI_NAME_PHANTOM_VALTER
        && phValter->pCharacterData->portraitId == 147 && phValter->pCharacterData->miniPortrait == 4
        && phValter->ranks[ITYPE_LANCE] >= WPN_EXP_A);
    EXPECT(phSelena->pCharacterData->nameTextId == GRADO_MSG_UI_NAME_PHANTOM_SELENA
        && phSelena->pCharacterData->portraitId == 149 && phSelena->pCharacterData->miniPortrait == 4
        && phSelena->ranks[ITYPE_ANIMA] >= WPN_EXP_A);
    EXPECT(phCaellach->pCharacterData->nameTextId == GRADO_MSG_UI_NAME_PHANTOM_CAELLACH
        && phCaellach->pCharacterData->portraitId == 145 && phCaellach->pCharacterData->miniPortrait == 4
        && phCaellach->ranks[ITYPE_AXE] >= WPN_EXP_A && phCaellach->ranks[ITYPE_SWORD] >= WPN_EXP_A);
    EXPECT(phRiev->pCharacterData->nameTextId == GRADO_MSG_UI_NAME_PHANTOM_RIEV
        && phRiev->pCharacterData->portraitId == 123 && phRiev->pCharacterData->miniPortrait == 4
        && phRiev->ranks[ITYPE_LIGHT] >= WPN_EXP_A);
    EXPECT(phGlen->pCharacterData->nameTextId == GRADO_MSG_UI_NAME_PHANTOM_GLEN
        && phGlen->pCharacterData->portraitId == 137 && phGlen->pCharacterData->miniPortrait == 4
        && phGlen->ranks[ITYPE_LANCE] >= WPN_EXP_A && phGlen->ranks[ITYPE_SWORD] >= WPN_EXP_A);

    /* Scripted chests via StartAvailableChestTileEvent */
    StartAvailableChestTileEvent(3, 2);   EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh17_ChestGarm);
    StartAvailableChestTileEvent(22, 2);  EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh17_ChestGleipnir);
    StartAvailableChestTileEvent(22, 15); EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh17_ChestRelic);
    goldBefore = gPlaySt.partyGoldAmount;
    GradoCh17_OpenChestGarm();
    GradoCh17_OpenChestGleipnir();
    GradoCh17_OpenChestRelic();
    GradoCh17_OpenChestRelic(); /* idempotent */
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 3000);

    /* Non-lethal Roderich retreat: mid-combat preserves pClassData, post-combat clears cleanly */
    DisplayDefeatTalkForPid(GRADO_CHAR_RODERICH);
    EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh17_RoderichWithdraw);
    GradoCh17_MarkRoderichWithdraw();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) != NULL && GetUnitFromCharId(GRADO_CHAR_RODERICH)->pClassData != NULL);
    GradoCh17_WithdrawRoderich();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) == NULL);

    /* Prayer stele unlocks CH-18X */
    GradoCh17_ReadPrayerStele();
    phValter->state |= US_DEAD;
    phSelena->state |= US_DEAD;
    phCaellach->state |= US_DEAD;
    phRiev->state |= US_DEAD;
    phGlen->state |= US_DEAD;
    GradoCh17_RecordClear();

    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_GARM, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_GLEIPNIR, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_DUESSEL_STAND, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    }

    /* Post-action phantom victory regression (PR #546 finding 4938166666):
     * 1. With ANY 4 phantoms defeated and 1 phantom alive (+ Roderich alive), no victory or withdrawal occurs.
     * 2. With all 5 phantoms defeated while Roderich is STILL ALIVE, post-action AFEV withdraws Roderich and clears CH-17.
     * 3. Double-execution guard: re-running after clear (or after DefeatAll sets EVFLAG_WIN) is a no-op. */
    {
        static const u8 kCh17Phantoms[5] = {
            GRADO_CHAR_PHANTOM_VALTER,
            GRADO_CHAR_PHANTOM_SELENA,
            GRADO_CHAR_PHANTOM_CAELLACH,
            GRADO_CHAR_PHANTOM_RIEV,
            GRADO_CHAR_PHANTOM_GLEN,
        };
        struct ExecTrace tr;
        int keepIdx, j;

        /* 1. Every individual phantom (each of the 5) alone + Roderich alive prevents victory */
        for (keepIdx = 0; keepIdx < 5; keepIdx++)
        {
            ResetTestWorld(GRADO_CHAPTER_CH17, 0, 1);
            GradoCh17_InitOpeningState();
            for (j = 0; j < 5; j++)
            {
                struct Unit * pu = GetUnitFromCharId(kCh17Phantoms[j]);
                EXPECT(pu != NULL);
                if (j == keepIdx)
                    continue;
                if (j % 2 == 0)
                    ClearUnit(pu);
                else
                    pu->state |= US_DEAD;
            }
            EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) != NULL);
            gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            sLastCalledEvent = NULL;
            EXPECT(HostRunWaitEvents() == 1);
            EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh17_CheckPhantomsDefeated);
            memset(&tr, 0, sizeof(tr));
            RunEventScr((const EventScr *)sLastCalledEvent, &tr);
            EXPECT(gEventSlots[EVT_SLOT_C] == 0);
            EXPECT(tr.textCount == 0 && tr.nextChapter == 0);
            EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) != NULL);
            EXPECT(CheckFlag(EVFLAG_WIN) == 0);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_CLEAR, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        }

        /* 2. Defeat the 5th phantom (Glen) while Roderich is STILL ALIVE -> victory + Roderich withdrawal! */
        ClearUnit(GetUnitFromCharId(GRADO_CHAR_PHANTOM_GLEN));
        EXPECT(AreAnyEnemyUnitDead() == 1); /* Roderich is still alive so DefeatAll cannot fire */
        sLastCalledEvent = NULL;
        EXPECT(HostRunWaitEvents() == 1);
        EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh17_CheckPhantomsDefeated);
        memset(&tr, 0, sizeof(tr));
        RunEventScr((const EventScr *)sLastCalledEvent, &tr);
        EXPECT(tr.textCount == 2);
        EXPECT(tr.textShown[0] == GRADO_MSG_SCN_CH17_DUESSEL_STAND);
        EXPECT(tr.textShown[1] == GRADO_MSG_SCN_CH17_END_01);
        EXPECT(tr.nextChapter == GRADO_CHAPTER_CH18);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) == NULL);
        EXPECT(CheckFlag(EVFLAG_TMP(19)) == 1);
        EXPECT(CheckFlag(EVFLAG_WIN) == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_RODERICH_RELICS, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_PHANTOM_VALTER, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_PHANTOM_SELENA, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_PHANTOM_CAELLACH, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_PHANTOM_RIEV, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_PHANTOM_GLEN, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH17_CLEAR, GRADO_CHAPTER_CH17, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        /* 3a. Re-running CheckPhantomsDefeated after clear must NOT double-trigger victory */
        memset(&tr, 0, sizeof(tr));
        RunEventScr(EventScr_GradoCh17_CheckPhantomsDefeated, &tr);
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(tr.textCount == 0 && tr.nextChapter == 0);

        /* 3b. When DefeatAll already sets EVFLAG_WIN (Roderich defeated earlier), CheckPhantomsDefeated must NOT double-trigger */
        ResetTestWorld(GRADO_CHAPTER_CH17, 0, 1);
        GradoCh17_InitOpeningState();
        for (j = 0; j < 5; j++)
            ClearUnit(GetUnitFromCharId(kCh17Phantoms[j]));
        {
            int ri;
            for (ri = FACTION_RED + 1; ri < FACTION_PURPLE; ri++)
            {
                struct Unit * ru = GetUnit(ri);
                if (UNIT_IS_VALID(ru) && ru->pCharacterData->number == GRADO_CHAR_CH18X_ECHO)
                    ClearUnit(ru);
            }
        }
        GradoCh17_WithdrawRoderich();
        SetFlag(EVFLAG_TMP(27));
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(AreAnyEnemyUnitDead() == 0);
        EXPECT(HostRunWaitEvents() == 2); /* DefeatAll (sets EVFLAG_WIN) + queued CheckPhantomsDefeated */
        EXPECT(CheckFlag(EVFLAG_WIN) == 1);
        memset(&tr, 0, sizeof(tr));
        RunEventScr(EventScr_GradoCh17_CheckPhantomsDefeated, &tr);
        EXPECT(gEventSlots[EVT_SLOT_C] == 0);
        EXPECT(tr.textCount == 0 && tr.nextChapter == 0);
    }
}

/* TEST-CH18-MAIN + TEST-CHOICE-FOURWAY: REAL EventScr bytecode execution across ALL 4 directions + cancel/B + EVBIT_MODIFY(0x1)/(0x0) + TEXTEND slot-C clobber regression + CH-18X locked vs unlocked + all 3 transition tones + ALL 3 playable Roderich outcomes (CAPTURED/KILLED/EXILED) + ALL 3 playable Lund outcomes (ABANDONED/CAPTURED/ESCAPED) through real chapter events! */
static void RunTestCh18FourWayAndAntagonists(void)
{
    static const u16 kExpectedConfirm[4] = {
        GRADO_MSG_SCN_CH18_DIR_CENTRAL_CONFIRM,
        GRADO_MSG_SCN_CH18_DIR_AUTONOMY_CONFIRM,
        GRADO_MSG_SCN_CH18_DIR_FOREIGN_CONFIRM,
        GRADO_MSG_SCN_CH18_DIR_RECKONING_CONFIRM,
    };
    static const u16 kExpectedCommitted[4] = {
        GRADO_MSG_SCN_CH18_DIR_CENTRAL,
        GRADO_MSG_SCN_CH18_DIR_AUTONOMY,
        GRADO_MSG_SCN_CH18_DIR_FOREIGN,
        GRADO_MSG_SCN_CH18_DIR_RECKONING,
    };
    static const EventScr sSyntheticTextEndClobber[] = {
        SVAL(EVT_SLOT_C, 1)
        TEXTEND
        ENDA
    };
    int dirIdx;

    /* 0. Regression: prove EV_CMD_ENDTEXT in RunEventScr actually clobbers gEventSlots[EVT_SLOT_C] to 0! */
    {
        struct ExecTrace clobberTr;
        ResetTestWorld(GRADO_CHAPTER_CH18, 0, 1);
        memset(&clobberTr, 0, sizeof(clobberTr));
        RunEventScr(sSyntheticTextEndClobber, &clobberTr);
        EXPECT(clobberTr.textEndCount == 1 && gEventSlots[EVT_SLOT_C] == 0);
        /* Negative controls: transition aliases remain read-only for WriteSymbol, and RecordTransition validates symbol & chapter! */
        EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18_TRANSITION_SMOOTH, GRADO_CHAPTER_CH18, 1) == GRADO_STATE_VALUE_READ_ONLY);
        EXPECT(GradoState_RecordTransition(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_INPUT);
        EXPECT(GradoState_RecordTransition(GRADO_FLAG_CH18_TRANSITION_SMOOTH, GRADO_CHAPTER_CH17) == GRADO_STATE_VALUE_CHAPTER);
    }

    for (dirIdx = 0; dirIdx < 4; dirIdx++)
    {
        struct ExecTrace tr;
        u16 val = 0, smooth = 0, mixed = 0, conflict = 0, rodOut = 0, lundOut = 0;
        /* Queue: pick wrong option -> press B/cancel (-1) -> pick dirIdx -> confirm Yes (0)! */
        int actions[4] = { (dirIdx + 1) % 4, -1, dirIdx, 0 };

        ResetTestWorld(GRADO_CHAPTER_CH18, 0, 1);
        ResetTestSram();
        EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH18) == &gGradoCh18Events);
        LoadUnits(gGradoCh18Events.playerUnitsInNormal);
        GradoCh18_InitOpeningState();

        /* Test CH-18X unlocked on even dirIdx, locked on odd dirIdx! */
        if (dirIdx % 2 == 0)
            GradoState_WriteSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH18, 1);

        /* Exercise ALL 3 Roderich outcomes (CAPTURED / KILLED / EXILED), ALL 3 Lund outcomes
         * (ABANDONED / CAPTURED / ESCAPED), AND all 3 transition tones through REAL chapter events!
         *   dirIdx 0: Free Elwin via Village(16,10) -> decline Roderich capture (B) -> capture Roderich via CHAR talk (Yes)
         *             -> Turn 5 Red Phase Lund failed-escape -> Roderich=CAPTURED, Lund=ABANDONED, SMOOTH
         *   dirIdx 1: Defeat Roderich & Lund in combat (Turn 5 Red Phase is a no-op on dead Lund)
         *             -> 2 delegates alive -> Roderich=KILLED, Lund=CAPTURED, MIXED
         *   dirIdx 2: Do NOT free Elwin -> Turn 5 Red Phase does NOT abandon Lund -> Turn 10 Blue Phase clear with both alive
         *             -> Duessel retired + 4 delegates alive -> Roderich=EXILED, Lund=ESCAPED, MIXED
         *   dirIdx 3: Free Elwin -> Amelia enters escape area (17,11) (no-op for non-Lund!) -> Lund enters blocked escape area (17,11)
         *             -> Roderich survives (EXILED), Lund=ABANDONED via AREA, 0 delegates alive -> CONFLICT */
        if (dirIdx == 0)
        {
            struct ExecTrace evTr;

            /* Surviving-Elwin history from CH-14: reopen holding-cell visit and free Elwin through real Village(16,10) */
            GradoState_WriteSymbol(GRADO_FLAG_CH14_ELWIN_SAVED, GRADO_CHAPTER_CH18, 1);
            ClearFlag(EVFLAG_TMP(20));
            sLastCalledEvent = NULL;
            EXPECT(HostRunLocationEvent(22, 14) == 1);
            EXPECT(sLastCalledEvent != NULL);
            memset(&evTr, 0, sizeof(evTr));
            RunEventScr((const EventScr *)sLastCalledEvent, &evTr);
            EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_ELWIN_FREED) == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == 1);

            /* Playable Roderich capture decision via real CHAR talk: first decline (B/-1), then accept via Duessel (Yes/0)! */
            EXPECT(HostFindCharEvent(GRADO_CHAR_AMELIA, GRADO_CHAR_RODERICH, 0) == 1);
            EXPECT(HostFindCharEvent(GRADO_CHAR_DUESSEL, GRADO_CHAR_RODERICH, 0) == 1);
            sLastCalledEvent = NULL;
            EXPECT(HostFindCharEvent(GRADO_CHAR_AMELIA, GRADO_CHAR_RODERICH, 1) == 1);
            EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh18_CaptureRoderich);
            {
                int declineAct[1] = { -1 };
                memset(&evTr, 0, sizeof(evTr));
                QueueMenus(declineAct, 1);
                RunEventScr((const EventScr *)sLastCalledEvent, &evTr);
                EXPECT(evTr.evbitModCount == 2 && evTr.evbitModTrace[0] == 1 && evTr.evbitModTrace[1] == 0);
                EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_RODERICH_CAPTURE_PROMPT) == 1);
                EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_RODERICH_CONTINUE) == 1);
                EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_RODERICH_CAPTURED) == 0);
                EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) != NULL);
                EXPECT(GradoState_ReadSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, &rodOut) == GRADO_STATE_VALUE_UNSET);
                /* Declining clears one-shot flag so Duessel (or Amelia) can parley again or keep fighting! */
                EXPECT(HostFindCharEvent(GRADO_CHAR_DUESSEL, GRADO_CHAR_RODERICH, 0) == 1);
            }
            sLastCalledEvent = NULL;
            EXPECT(HostFindCharEvent(GRADO_CHAR_DUESSEL, GRADO_CHAR_RODERICH, 1) == 1);
            EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh18_CaptureRoderich);
            {
                int acceptAct[1] = { 0 };
                memset(&evTr, 0, sizeof(evTr));
                QueueMenus(acceptAct, 1);
                RunEventScr((const EventScr *)sLastCalledEvent, &evTr);
                EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_RODERICH_CAPTURE_PROMPT) == 1);
                EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_RODERICH_CAPTURED) == 1);
                EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_RODERICH_CONTINUE) == 0);
                EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) == NULL);
                EXPECT(HostFindCharEvent(GRADO_CHAR_AMELIA, GRADO_CHAR_RODERICH, 0) == 0);
                EXPECT(GradoState_ReadSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, &rodOut) == GRADO_STATE_VALUE_VALID
                    && rodOut == GRADO_RODERICH_CAPTURED);
            }

            /* Playable Lund failed-escape via Turn 5 Red Phase interception after Elwin testimony */
            gPlaySt.chapterTurnNumber = 5;
            gPlaySt.faction = FACTION_RED;
            sLastCalledEvent = NULL;
            EXPECT(HostRunPhaseSwitchEvents() == 1);
            EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh18_LundTurnEscape);
            memset(&evTr, 0, sizeof(evTr));
            RunEventScr((const EventScr *)sLastCalledEvent, &evTr);
            EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_LUND_ABANDONED) == 1);
            EXPECT(GetUnitFromCharId(GRADO_CHAR_LUND) == NULL);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, &lundOut) == GRADO_STATE_VALUE_VALID
                && lundOut == GRADO_LUND_ABANDONED);
        }
        else if (dirIdx == 1)
        {
            int k, killed = 0;
            struct ExecTrace evTr;

            GradoCh18_FreeElwin();
            GetUnitFromCharId(GRADO_CHAR_RODERICH)->state |= US_DEAD;
            GetUnitFromCharId(GRADO_CHAR_LUND)->state |= US_DEAD;
            /* Turn 5 Red Phase on already-defeated Lund must NOT overwrite combat capture with ABANDONED! */
            gPlaySt.chapterTurnNumber = 5;
            gPlaySt.faction = FACTION_RED;
            sLastCalledEvent = NULL;
            EXPECT(HostRunPhaseSwitchEvents() == 1);
            memset(&evTr, 0, sizeof(evTr));
            RunEventScr((const EventScr *)sLastCalledEvent, &evTr);
            EXPECT(evTr.textCount == 0);
            for (k = FACTION_GREEN + 1; k < FACTION_RED && killed < 2; k++)
            {
                struct Unit * u = GetUnit(k);
                if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH18_DELEGATE) { u->state |= US_DEAD; killed++; }
            }
        }
        else if (dirIdx == 2)
        {
            struct ExecTrace evTr;

            /* Elwin NOT freed: Turn 5 Red Phase does NOT fail Lund's escape! */
            gPlaySt.chapterTurnNumber = 5;
            gPlaySt.faction = FACTION_RED;
            sLastCalledEvent = NULL;
            EXPECT(HostRunPhaseSwitchEvents() == 1);
            memset(&evTr, 0, sizeof(evTr));
            RunEventScr((const EventScr *)sLastCalledEvent, &evTr);
            EXPECT(evTr.textCount == 0);
            EXPECT(GetUnitFromCharId(GRADO_CHAR_LUND) != NULL);

            GradoState_WriteSymbol(GRADO_STATE_RETREAT_DUESSEL, GRADO_CHAPTER_CH18, 1);
            /* Trigger Turn 10 Blue Phase chapter ending through real turn event! */
            gPlaySt.chapterTurnNumber = 10;
            gPlaySt.faction = FACTION_BLUE;
            sLastCalledEvent = NULL;
            EXPECT(HostRunPhaseSwitchEvents() == 1);
            EXPECT(sLastCalledEvent == (const u16 *)gGradoCh18Events.endingSceneEvents);
        }
        else if (dirIdx == 3)
        {
            int k;
            struct ExecTrace evTr;
            struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            struct Unit * lund = GetUnitFromCharId(GRADO_CHAR_LUND);

            GradoState_WriteSymbol(GRADO_FLAG_CH14_ELWIN_SAVED, GRADO_CHAPTER_CH18, 1);
            GradoCh18_FreeElwin();
            /* Non-Lund unit entering escape corridor (17,11) must NOT trigger Lund escape/abandon! */
            amelia->xPos = 23; amelia->yPos = 15;
            gActiveUnit = amelia;
            sLastCalledEvent = NULL;
            EXPECT(HostRunWaitEvents() == 1);
            EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh18_LundEscapeArea);
            memset(&evTr, 0, sizeof(evTr));
            RunEventScr((const EventScr *)sLastCalledEvent, &evTr);
            EXPECT(evTr.textCount == 0);
            EXPECT(GetUnitFromCharId(GRADO_CHAR_LUND) != NULL);

            /* Lund entering sealed escape corridor (23,15) triggers ABANDONED through AREA event! */
            lund->xPos = 23; lund->yPos = 15;
            gActiveUnit = lund;
            sLastCalledEvent = NULL;
            EXPECT(HostRunWaitEvents() == 1);
            EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh18_LundEscapeArea);
            memset(&evTr, 0, sizeof(evTr));
            RunEventScr((const EventScr *)sLastCalledEvent, &evTr);
            EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_LUND_ABANDONED) == 1);
            EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_LUND_ESCAPED) == 0);
            EXPECT(GetUnitFromCharId(GRADO_CHAR_LUND) == NULL);

            for (k = FACTION_GREEN + 1; k < FACTION_RED; k++)
            {
                struct Unit * u = GetUnit(k);
                if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH18_DELEGATE) u->state |= US_DEAD;
            }
        }

        memset(&tr, 0, sizeof(tr));
        QueueMenus(actions, 4);
        RunEventScr(gGradoCh18Events.endingSceneEvents, &tr);

        /* Verify EVBIT_MODIFY(0x1) locked choice/confirm and EVBIT_MODIFY(0x0) restored after! */
        EXPECT(tr.evbitModCount == 2 && tr.evbitModTrace[0] == 1 && tr.evbitModTrace[1] == 0);
        /* Verify TEXTEND actually ran (and clobbered slot C), yet CH-18X routing still succeeded! */
        EXPECT(tr.textEndCount >= 4);
        /* Verify exact choice-specific confirmation AND committed texts (excluding the other 3)! */
        EXPECT(CountTextShown(&tr, kExpectedConfirm[dirIdx]) == 1);
        {
            int other;
            for (other = 0; other < 4; other++)
                EXPECT(CountTextShown(&tr, kExpectedCommitted[other]) == (other == dirIdx ? 1 : 0));
        }
        /* Verify CH-18X lock/unlock routing via real MNC2 bytecode even after TEXTEND clobbers slot C! */
        EXPECT(tr.nextChapter == ((dirIdx % 2 == 0) ? GRADO_CHAPTER_CH18X : GRADO_CHAPTER_CHFINAL));

        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == (u16)(dirIdx + 1));
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, &rodOut) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, &lundOut) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_TRANSITION_SMOOTH, GRADO_CHAPTER_CH18, &smooth) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_TRANSITION_MIXED, GRADO_CHAPTER_CH18, &mixed) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_TRANSITION_CONFLICT, GRADO_CHAPTER_CH18, &conflict) == GRADO_STATE_VALUE_VALID);
            if (dirIdx == 0)
            {
                EXPECT(rodOut == GRADO_RODERICH_CAPTURED && lundOut == GRADO_LUND_ABANDONED);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == 1);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_ABDICATE, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == 1);
                EXPECT(smooth == 1 && mixed == 0 && conflict == 0);
            }
            else if (dirIdx == 1)
            {
                EXPECT(rodOut == GRADO_RODERICH_KILLED && lundOut == GRADO_LUND_CAPTURED);
                EXPECT(smooth == 0 && mixed == 1 && conflict == 0);
            }
            else if (dirIdx == 2)
            {
                EXPECT(rodOut == GRADO_RODERICH_EXILED && lundOut == GRADO_LUND_ESCAPED);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_FORCED_TRANSITION, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == 1);
                EXPECT(smooth == 0 && mixed == 1 && conflict == 0);
            }
            else
            {
                EXPECT(rodOut == GRADO_RODERICH_EXILED && lundOut == GRADO_LUND_ABANDONED);
                EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_DELEGATE_COLLAPSE, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == 1);
                EXPECT(smooth == 0 && mixed == 0 && conflict == 1);
            }
        }
    }

    /* Killed-Elwin history (Finding 4974704249): when GRADO_FLAG_CH14_ELWIN_SAVED == 0,
     * CH-18 closes the holding-cell visit, refuses to resurrect Elwin or show his rescue text even
     * if EventScr_GradoCh18_FreeElwin executes directly, and leaves Lund's exits unsealed (ESCAPED). */
    {
        struct ExecTrace evTr;
        struct Unit * lund;
        u16 lundOut = 0, elwinFreed = 0;

        ResetTestWorld(GRADO_CHAPTER_CH18, 0, 1);
        GradoCh18_InitOpeningState();
        /* InitOpeningState closes Village(16,10) when Elwin died in CH-14. */
        EXPECT(CheckFlag(EVFLAG_TMP(20)));
        sLastCalledEvent = NULL;
        EXPECT(HostRunLocationEvent(22, 14) == 0);
        /* Even if EventScr_GradoCh18_FreeElwin runs directly, it skips ELWIN_FREED dialogue & flag! */
        ClearFlag(EVFLAG_TMP(20));
        sLastCalledEvent = NULL;
        EXPECT(HostRunLocationEvent(22, 14) == 1);
        EXPECT(sLastCalledEvent != NULL);
        memset(&evTr, 0, sizeof(evTr));
        RunEventScr((const EventScr *)sLastCalledEvent, &evTr);
        EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_ELWIN_FREED) == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, &elwinFreed) == GRADO_STATE_VALUE_VALID
            && elwinFreed == 0);

        /* Turn 5 Red Phase does NOT abandon Lund when Elwin died in CH-14. */
        gPlaySt.chapterTurnNumber = 5;
        gPlaySt.faction = FACTION_RED;
        EXPECT(GradoCh18_TryLundFailedEscape() == 0);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_LUND) != NULL);

        /* Lund entering escape corridor (18,12) escapes cleanly instead of ABANDONED. */
        lund = GetUnitFromCharId(GRADO_CHAR_LUND);
        EXPECT(lund != NULL);
        lund->xPos = 24; lund->yPos = 16;
        gActiveUnit = lund;
        sLastCalledEvent = NULL;
        EXPECT(HostRunWaitEvents() == 1);
        EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh18_LundEscapeArea);
        memset(&evTr, 0, sizeof(evTr));
        RunEventScr((const EventScr *)sLastCalledEvent, &evTr);
        EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_LUND_ESCAPED) == 1);
        EXPECT(CountTextShown(&evTr, GRADO_MSG_SCN_CH18_LUND_ABANDONED) == 0);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_LUND) == NULL);
        GradoCh18_RecordClear();
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, &lundOut) == GRADO_STATE_VALUE_VALID
            && lundOut == GRADO_LUND_ESCAPED);
    }
}

/* TEST-CH18X-MAIN: Repeatable AREA(0) prevents enemy consumption, rout does NOT end chapter early,
 * BOTH present AND absent (retired + undeployed) branches verified for ALL 4 companions (Duessel, Knoll,
 * Cormag, Natasha), 5th memory triggers early clear via EventScr bytecode on both present & absent-core
 * paths, Turn 9 fallback still works, plus chest & SRAM! */
static void RunTestCh18xMemoryShrine(void)
{
    static const s8 kMemCoords[5][2] = { { 12, 2 }, { 4, 3 }, { 19, 3 }, { 4, 13 }, { 19, 13 } };
    static const u16 kActiveMsgs[5] = {
        GRADO_MSG_SCN_CH18X_RESP_AMELIA,
        GRADO_MSG_SCN_CH18X_RESP_DUESSEL,
        GRADO_MSG_SCN_CH18X_RESP_KNOLL,
        GRADO_MSG_SCN_CH18X_RESP_CORMAG,
        GRADO_MSG_SCN_CH18X_RESP_NATASHA,
    };
    static const u16 kAbsentMsgs[5] = {
        GRADO_MSG_SCN_CH18X_RESP_AMELIA,
        GRADO_MSG_SCN_CH18X_RESP_DUESSEL_ABSENT,
        GRADO_MSG_SCN_CH18X_RESP_KNOLL_ABSENT,
        GRADO_MSG_SCN_CH18X_RESP_CORMAG_ABSENT,
        GRADO_MSG_SCN_CH18X_RESP_NATASHA_ABSENT,
    };
    struct Unit * amelia;
    struct Unit * echoAt92 = NULL;
    struct ExecTrace tr;
    u16 val = 0;
    int i;

    /* A. All 4 companions ABSENT (Duessel & Knoll retired via RETREAT flags; Cormag undeployed; Natasha absent/NULL):
     *    prove enemy non-consumption, non-rout, exact absence-substitute dialogue on all 4 companion tiles,
     *    and full 5/5 completion advancing to CH-FINAL + SRAM persistence! */
    ResetTestWorld(GRADO_CHAPTER_CH18X, 0, 1);
    ResetTestSram();
    EXPECT(GetChapterEventDataPointer(GRADO_CHAPTER_CH18X) == &gGradoCh18xEvents);
    LoadUnits(gGradoCh18xEvents.playerUnitsInNormal);
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_DUESSEL, GRADO_CHAPTER_CH18X, 1);
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH18X, 1);
    GetUnitFromCharId(GRADO_CHAR_CORMAG)->state |= US_NOT_DEPLOYED;
    ClearUnit(GetUnitFromCharId(GRADO_CHAR_NATASHA));
    GradoCh18x_InitOpeningState();

    /* 1. Enemy acting on memory tile (9,2) must NOT consume or disable the AREA(0) trigger! */
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && u->xPos == 12 && u->yPos == 2) { echoAt92 = u; break; }
    }
    EXPECT(echoAt92 != NULL);
    gActiveUnit = echoAt92;
    sLastCalledEvent = NULL;
    EXPECT(HostRunWaitEvents() == 1);
    EXPECT(sLastCalledEvent != NULL);
    memset(&tr, 0, sizeof(tr));
    RunEventScr((const EventScr *)sLastCalledEvent, &tr);
    EXPECT(tr.textCount == 0 && tr.nextChapter == 0);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_RESPONSE_AMELIA, GRADO_CHAPTER_CH18X, &val) == GRADO_STATE_VALUE_VALID && val == 0);

    /* 2. Rout (killing all 5 enemies, including stationary echo at (9,2)) must NOT end CH-18X early! */
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u)) u->state |= US_DEAD;
    }
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 12; amelia->yPos = 8; /* off memory tiles */
    gActiveUnit = amelia;
    sLastCalledEvent = NULL;
    EXPECT(HostRunWaitEvents() == 0);
    EXPECT(sLastCalledEvent == NULL);
    /* Phase switch with all enemies dead also must NOT auto-end CH-18X (GOAL_TYPE_DEFENSE)! */
    gPlaySt.chapterTurnNumber = 4;
    gPlaySt.faction = FACTION_BLUE;
    sLastCalledEvent = NULL;
    EXPECT(HostRunPhaseSwitchEvents() == 0);
    EXPECT(sLastCalledEvent == NULL);

    /* 3. Collect memories 0..3 with all companions absent -> exact absence-substitute dialogue (NEVER active)! */
    for (i = 0; i < 4; i++)
    {
        amelia->xPos = kMemCoords[i][0];
        amelia->yPos = kMemCoords[i][1];
        gActiveUnit = amelia;
        sLastCalledEvent = NULL;
        EXPECT(HostRunWaitEvents() == 1);
        EXPECT(sLastCalledEvent != NULL);
        memset(&tr, 0, sizeof(tr));
        RunEventScr((const EventScr *)sLastCalledEvent, &tr);
        EXPECT(tr.textCount == 1 && tr.nextChapter == 0);
        EXPECT(tr.textShown[0] == kAbsentMsgs[i]);
        if (i >= 1)
            EXPECT(CountTextShown(&tr, kActiveMsgs[i]) == 0);
    }
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_MEMORY, GRADO_CHAPTER_CH18X, &val) == GRADO_STATE_VALUE_VALID && val == 4);

    /* Re-waiting on already-collected memory tile (9,2) plays NO duplicate dialogue and does NOT end chapter! */
    amelia->xPos = 12; amelia->yPos = 2;
    gActiveUnit = amelia;
    sLastCalledEvent = NULL;
    EXPECT(HostRunWaitEvents() == 1);
    EXPECT(sLastCalledEvent != NULL);
    memset(&tr, 0, sizeof(tr));
    RunEventScr((const EventScr *)sLastCalledEvent, &tr);
    EXPECT(tr.textCount == 0 && tr.nextChapter == 0);

    /* Chest at (9,10) */
    StartAvailableChestTileEvent(12, 14);
    EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh18x_Chest);
    GradoCh18x_OpenChest();
    GradoCh18x_RecordCollapseWarn();

    /* 4. Collecting the 5th memory (absent Natasha) shows Natasha absence substitute AND advances to CH-FINAL! */
    amelia->xPos = kMemCoords[4][0];
    amelia->yPos = kMemCoords[4][1];
    gActiveUnit = amelia;
    sLastCalledEvent = NULL;
    EXPECT(HostRunWaitEvents() == 1);
    EXPECT(sLastCalledEvent != NULL);
    memset(&tr, 0, sizeof(tr));
    RunEventScr((const EventScr *)sLastCalledEvent, &tr);
    EXPECT(tr.textCount == 2 && tr.textEndCount == 2 && tr.nextChapter == GRADO_CHAPTER_CHFINAL);
    EXPECT(tr.textShown[0] == GRADO_MSG_SCN_CH18X_RESP_NATASHA_ABSENT);
    EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH18X_RESP_NATASHA) == 0);
    EXPECT(tr.textShown[1] == GRADO_MSG_SCN_CH18X_END_01);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_MEMORY, GRADO_CHAPTER_CH18X, &val) == GRADO_STATE_VALUE_VALID && val == 5);

    WriteGameSave(SAVE_ID_GAME0);
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    {
        struct GradoStateLoadDiagnostic diag;
        EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_CLEAR, GRADO_CHAPTER_CH18X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_MEMORY, GRADO_CHAPTER_CH18X, &val) == GRADO_STATE_VALUE_VALID && val == 5);
    }

    /* B. All 4 companions PRESENT (alive, deployed, not retired) -> exact active-character responses! */
    ResetTestWorld(GRADO_CHAPTER_CH18X, 0, 1);
    LoadUnits(gGradoCh18xEvents.playerUnitsInNormal);
    GradoCh18x_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    for (i = 0; i < 5; i++)
    {
        amelia->xPos = kMemCoords[i][0];
        amelia->yPos = kMemCoords[i][1];
        gActiveUnit = amelia;
        sLastCalledEvent = NULL;
        EXPECT(HostRunWaitEvents() == 1);
        EXPECT(sLastCalledEvent != NULL);
        memset(&tr, 0, sizeof(tr));
        RunEventScr((const EventScr *)sLastCalledEvent, &tr);
        EXPECT(tr.textShown[0] == kActiveMsgs[i]);
        if (i >= 1)
            EXPECT(CountTextShown(&tr, kAbsentMsgs[i]) == 0);
        if (i < 4)
            EXPECT(tr.textCount == 1 && tr.nextChapter == 0);
        else
            EXPECT(tr.textCount == 2 && tr.textShown[1] == GRADO_MSG_SCN_CH18X_END_01 && tr.nextChapter == GRADO_CHAPTER_CHFINAL);
    }

    /* C. Mixed presence (Knoll retired only; Duessel, Cormag, Natasha active): Knoll tile substitutes, others stay active! */
    ResetTestWorld(GRADO_CHAPTER_CH18X, 0, 1);
    LoadUnits(gGradoCh18xEvents.playerUnitsInNormal);
    GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH18X, 1);
    GradoCh18x_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    for (i = 0; i < 5; i++)
    {
        u16 expMsg = (i == 2) ? kAbsentMsgs[i] : kActiveMsgs[i];
        u16 forbiddenMsg = (i == 2) ? kActiveMsgs[i] : kAbsentMsgs[i];
        amelia->xPos = kMemCoords[i][0];
        amelia->yPos = kMemCoords[i][1];
        gActiveUnit = amelia;
        sLastCalledEvent = NULL;
        EXPECT(HostRunWaitEvents() == 1);
        memset(&tr, 0, sizeof(tr));
        RunEventScr((const EventScr *)sLastCalledEvent, &tr);
        EXPECT(tr.textShown[0] == expMsg);
        if (i >= 1)
            EXPECT(CountTextShown(&tr, forbiddenMsg) == 0);
    }

    /* D. Turn 9 timed exit fallback still ends CH-18X even when fewer than 5 memories were collected! */
    ResetTestWorld(GRADO_CHAPTER_CH18X, 0, 1);
    GradoCh18x_InitOpeningState();
    gPlaySt.chapterTurnNumber = 9;
    gPlaySt.faction = FACTION_BLUE;
    sLastCalledEvent = NULL;
    EXPECT(HostRunPhaseSwitchEvents() == 1);
    EXPECT(sLastCalledEvent == (const u16 *)gGradoCh18xEvents.endingSceneEvents);
    memset(&tr, 0, sizeof(tr));
    RunEventScr((const EventScr *)sLastCalledEvent, &tr);
    EXPECT(tr.nextChapter == GRADO_CHAPTER_CHFINAL);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18X_CLEAR, GRADO_CHAPTER_CH18X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
}

/* TEST-CHFINAL-MAIN: BOSS-DREAM authorized baseline (HP72/Pow24/Def22/Res22), all 5 individual FEAT-DREAM-READ flags
 * verified BOTH individually (one adverse choice at a time) AND combined/clean, exact direction-specific ending text
 * assertions across all 4 parallel endings, & REQ-STATE-SAFE unset-direction fallback! */
static void RunTestChFinalDreamAndEndings(void)
{
    static const u16 kEndingOpenMsgs[4] = {
        GRADO_MSG_SCN_ENDING_CENTRAL_OPEN,
        GRADO_MSG_SCN_ENDING_AUTONOMY_OPEN,
        GRADO_MSG_SCN_ENDING_FOREIGN_OPEN,
        GRADO_MSG_SCN_ENDING_RECKONING_OPEN,
    };
    static const u16 kEndingCloseMsgs[4] = {
        GRADO_MSG_SCN_ENDING_CENTRAL_CLOSE,
        GRADO_MSG_SCN_ENDING_AUTONOMY_CLOSE,
        GRADO_MSG_SCN_ENDING_FOREIGN_CLOSE,
        GRADO_MSG_SCN_ENDING_RECKONING_CLOSE,
    };
    u16 dir, val = 0;
    struct Unit * dream;
    struct ExecTrace tr;
    int cIdx;

    /* 1. All 5 individual named-flag reads active simultaneously (TRUTH=SEALED, RATION=CAPITAL, DATA=RETAIN, MED=REFUSE, RODERICH=KILLED) */
    ResetTestWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
    GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CHFINAL, GRADO_TRUTH_SEALED);
    GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CHFINAL, GRADO_RATION_CAPITAL);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CHFINAL, GRADO_RAUSTEN_DATA_RETAIN);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CHFINAL, GRADO_RAUSTEN_MED_REFUSE);
    GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CHFINAL, GRADO_RODERICH_KILLED);

    GradoChFinal_InitOpeningState();
    dream = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
    EXPECT(dream != NULL && dream->maxHP == 72 && dream->pow == 24 && dream->skl == 20 && dream->spd == 18 && dream->lck == 0 && dream->def == 22 && dream->res == 22);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_CHFINAL_MED_NPC) == NULL); /* MED == REFUSE cancels med NPCs! */
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CHFINAL_ECHO_FOE) == 16); /* 12 base + 4 flag waves! */
    EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_GORGON,     4,  2) == 1);
    EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_WIGHT,      20, 5) == 1);
    EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_MOGALL,     14, 4) == 1);
    EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_DEATHGOYLE, 21, 5) == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_WITNESS, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ABANDON, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_DATA, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_MARTYR, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* 2. Negative control: clean earlier choices spawn ZERO consequence waves AND deploy allied med NPCs with B staff rank (Physic-capable)! */
    ResetTestWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
    GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CHFINAL, GRADO_TRUTH_FULL);
    GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CHFINAL, GRADO_RATION_EVEN);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CHFINAL, GRADO_RAUSTEN_DATA_JOINT);
    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CHFINAL, GRADO_RAUSTEN_MED_FULL);
    GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CHFINAL, GRADO_RODERICH_CAPTURED);
    GradoChFinal_InitOpeningState();
    {
        struct Unit * medNpc = GetUnitFromCharId(GRADO_CHAR_CHFINAL_MED_NPC);
        EXPECT(medNpc != NULL && medNpc->xPos == 11 && medNpc->yPos == 16);
        EXPECT(medNpc->pCharacterData->nameTextId >= 3414 && medNpc->pCharacterData->descTextId >= 3414);
        EXPECT(medNpc->items[0] == ITEM_STAFF_PHYSIC && medNpc->items[1] == ITEM_STAFF_RESTORE);
        EXPECT(medNpc->ranks[ITYPE_STAFF] >= WPN_EXP_B);
        /* Guard against off-by-one indexing clobbering 0xAA / 0xAD enemy squad slots! */
        EXPECT(sTestCharData[GRADO_CHAR_CH18_DELEGATE].nameTextId >= 3414);
        EXPECT(sTestCharData[GRADO_CHAR_CH18_COUP_GUARD].nameTextId < 3414);
        EXPECT(sTestCharData[GRADO_CHAR_CHFINAL_ECHO_FOE].nameTextId < 3414);
    }
    EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CHFINAL_ECHO_FOE) == 12); /* base only */
    EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_GORGON,     4,  2) == 0);
    EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_WIGHT,      20, 5) == 0);
    EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_MOGALL,     14, 4) == 0);
    EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_DEATHGOYLE, 21, 5) == 0);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_WITNESS, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ABANDON, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_DATA,    GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_MARTYR,  GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 0);

    /* 2b. Independent one-adverse-choice-at-a-time matrix (proving each named flag controls ONLY its own wave/NPC!):
     *     0: TRUTH_SEALED only -> WITNESS + Gorgon@(5,5), Med NPC present
     *     1: RATION_CAPITAL only -> ABANDON + Wight@(14,5), Med NPC present
     *     2: RAUSTEN_DATA_RETAIN only -> DATA + Mogall@(10,4), Med NPC present
     *     3: RAUSTEN_MED_REFUSE only -> MED_REFUSE + Med NPC ABSENT, 0 adverse waves
     *     4: RODERICH_KILLED only -> MARTYR + Deathgoyle@(15,5), Med NPC present */
    for (cIdx = 0; cIdx < 5; cIdx++)
    {
        u16 fWit = 0, fAban = 0, fDat = 0, fMar = 0, fMedRef = 0;
        struct Unit * medNpc;

        ResetTestWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_TRUTH,        GRADO_CHAPTER_CHFINAL, cIdx == 0 ? GRADO_TRUTH_SEALED        : GRADO_TRUTH_FULL);
        GradoState_WriteSymbol(GRADO_STATE_RATION,       GRADO_CHAPTER_CHFINAL, cIdx == 1 ? GRADO_RATION_CAPITAL      : GRADO_RATION_EVEN);
        GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CHFINAL, cIdx == 2 ? GRADO_RAUSTEN_DATA_RETAIN : GRADO_RAUSTEN_DATA_JOINT);
        GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED,  GRADO_CHAPTER_CHFINAL, cIdx == 3 ? GRADO_RAUSTEN_MED_REFUSE  : GRADO_RAUSTEN_MED_FULL);
        GradoState_WriteSymbol(GRADO_STATE_RODERICH,     GRADO_CHAPTER_CHFINAL, cIdx == 4 ? GRADO_RODERICH_KILLED     : GRADO_RODERICH_EXILED);

        GradoChFinal_InitOpeningState();
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_WITNESS,    GRADO_CHAPTER_CHFINAL, &fWit)    == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ABANDON,    GRADO_CHAPTER_CHFINAL, &fAban)   == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_DATA,       GRADO_CHAPTER_CHFINAL, &fDat)    == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_MARTYR,     GRADO_CHAPTER_CHFINAL, &fMar)    == GRADO_STATE_VALUE_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_MED_REFUSE,  GRADO_CHAPTER_CHFINAL, &fMedRef) == GRADO_STATE_VALUE_VALID);

        EXPECT(fWit    == (cIdx == 0 ? 1 : 0));
        EXPECT(fAban   == (cIdx == 1 ? 1 : 0));
        EXPECT(fDat    == (cIdx == 2 ? 1 : 0));
        EXPECT(fMedRef == (cIdx == 3 ? 1 : 0));
        EXPECT(fMar    == (cIdx == 4 ? 1 : 0));

        EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_GORGON,     4,  2) == (cIdx == 0 ? 1 : 0));
        EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_WIGHT,      20, 5) == (cIdx == 1 ? 1 : 0));
        EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_MOGALL,     14, 4) == (cIdx == 2 ? 1 : 0));
        EXPECT(HasRedUnitAt(GRADO_CHAR_CHFINAL_ECHO_FOE, CLASS_DEATHGOYLE, 21, 5) == (cIdx == 4 ? 1 : 0));
        EXPECT(CountCharInFaction(FACTION_RED, GRADO_CHAR_CHFINAL_ECHO_FOE) == (cIdx == 3 ? 12 : 13));

        medNpc = GetUnitFromCharId(GRADO_CHAR_CHFINAL_MED_NPC);
        if (cIdx == 3)
            EXPECT(medNpc == NULL);
        else
            EXPECT(medNpc != NULL && medNpc->pClassData->number == CLASS_BISHOP && medNpc->xPos == 11 && medNpc->yPos == 16);
    }

    /* 3. All 4 parallel endings display ONLY their exact direction-specific ending dialogue and reach credits via SRAM! */
    for (dir = GRADO_DIR_CENTRAL; dir <= GRADO_DIR_RECKONING; dir++)
    {
        int other;

        ResetTestWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        ResetTestSram();
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, dir);
        GradoChFinal_InitOpeningState();
        GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM)->state |= US_DEAD;
        memset(&tr, 0, sizeof(tr));
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
        EXPECT(tr.hitCredits == 1);
        EXPECT(tr.textCount >= 6 && tr.textShown[0] == kEndingOpenMsgs[dir - 1]);
        EXPECT(tr.textShown[tr.textCount - 1] == kEndingCloseMsgs[dir - 1]);
        for (other = 0; other < 4; other++)
        {
            EXPECT(CountTextShown(&tr, kEndingOpenMsgs[other]) == (other == (int)(dir - 1) ? 1 : 0));
            EXPECT(CountTextShown(&tr, kEndingCloseMsgs[other]) == (other == (int)(dir - 1) ? 1 : 0));
        }
        WriteGameSave(SAVE_ID_GAME0);
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        {
            struct GradoStateLoadDiagnostic diag;
            EXPECT(GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag) == GRADO_STATE_LOAD_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_SEALED, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == dir);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_CLEAR, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        }
    }

    /* 4. REQ-STATE-SAFE: missing STATE-DIRECTION triggers explicit 4-way fallback prompt & exact RECKONING ending text! */
    ResetTestWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
    GradoChFinal_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM)->state |= US_DEAD;
    {
        int actions[2] = { 3, 0 }; /* Choose RECKONING (index 3) -> Yes (0) */
        int other;
        memset(&tr, 0, sizeof(tr));
        QueueMenus(actions, 2);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &tr);
        EXPECT(tr.hitCredits == 1);
        for (other = 0; other < 4; other++)
        {
            EXPECT(CountTextShown(&tr, kEndingOpenMsgs[other]) == (other == 3 ? 1 : 0));
            EXPECT(CountTextShown(&tr, kEndingCloseMsgs[other]) == (other == 3 ? 1 : 0));
        }
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_DIR_RECKONING);
    }
}

/* Chapter titles cover ALL 22 chapters (titleId 0..21; negative control 22 == FALSE)! */
static void RunTestAll22ChapterTitles(void)
{
    u32 buf[64 * 8];
    u32 id;
    for (id = 0; id <= 21; id++)
        EXPECT(GradoChapterTitle_RenderToBuffer(buf, id) == TRUE);
    EXPECT(GradoChapterTitle_RenderToBuffer(buf, 22) == FALSE);
}

int main(void)
{
    RunTestCh17LastOfSix();
    RunTestCh18FourWayAndAntagonists();
    RunTestCh18xMemoryShrine();
    RunTestChFinalDreamAndEndings();
    RunTestAll22ChapterTitles();
    printf("{\"status\":\"ok\",\"tests\":[\"TEST-CH17-MAIN\",\"TEST-CH18-MAIN\",\"TEST-CH18X-MAIN\",\"TEST-CHFINAL-MAIN\",\"TEST-CHOICE-FOURWAY\",\"TEST-CH-TITLES-0..21\"]}\n");
    return 0;
}
