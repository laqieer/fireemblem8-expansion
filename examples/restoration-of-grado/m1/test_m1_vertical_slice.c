#include "global.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "agb_sram.h"
#include "bmbattle.h"
#include "bmdifficulty.h"
#include "bmitem.h"
#include "bmmind.h"
#include "bmreliance.h"
#include "bmsave.h"
#include "chap_title.h"
#include "EAstdlib.h"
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

#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"

/* Real globals and minimal deterministic FE8 engine harness for M1 native C tests. */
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
CONST_DATA struct SupportBonuses gAffinityBonuses[] = {
    { .affinity = 1, .bonusAttack = 1, .bonusHit = 5, .bonusAvoid = 5, .bonusCrit = 5 },
    { .affinity = 2, .bonusDefense = 1, .bonusAvoid = 5, .bonusCrit = 5, .bonusDodge = 5 },
    { .affinity = 3, .bonusAttack = 1, .bonusHit = 5, .bonusCrit = 5, .bonusDodge = 5 },
    { .affinity = 4, .bonusDefense = 1, .bonusHit = 5, .bonusAvoid = 5, .bonusDodge = 5 },
    { .affinity = 5, .bonusHit = 5, .bonusAvoid = 5, .bonusCrit = 5, .bonusDodge = 5 },
    { .affinity = 6, .bonusAttack = 1, .bonusDefense = 1, .bonusHit = 5, .bonusCrit = 5 },
    { .affinity = 7, .bonusAttack = 1, .bonusDefense = 1, .bonusAvoid = 5, .bonusDodge = 5 },
    { 0 },
};

static CONST_DATA struct ClassData sEmptyClassData = { .number = 0 };
static int sBonusApplyCount[0x100];
static int sLastBonusLevelCount[0x100];
static int sSupplyEnabled = 1;
static int sAdjacentSupplyPid = 0;
static int sDefeatTalkCount = 0;
static u16 sLastDefeatMsg = 0;
static const u16 * sLastBattleEvent = NULL;
static u16 sTestAutoMenuChoice = GRADO_LEGITIMACY_UNSET;

enum GradoTestDifficulty
{
    GRADO_DIFF_EASY = 0,
    GRADO_DIFF_NORMAL = 1,
    GRADO_DIFF_HARD = 2,
};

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

static void ApplyTestDifficulty(enum GradoTestDifficulty diff)
{
    gPlaySt.chapterStateBits &= ~(PLAY_FLAG_HARD | PLAY_FLAG_TUTORIAL);
    if (diff == GRADO_DIFF_EASY)
    {
        gPlaySt.config.controller = 0;
    }
    else if (diff == GRADO_DIFF_NORMAL)
    {
        gPlaySt.config.controller = 1;
    }
    else
    {
        gPlaySt.config.controller = 1;
        gPlaySt.chapterStateBits |= PLAY_FLAG_HARD;
    }
}

/* Engine flag/unit/menu stubs matching exact FE8 semantics. */
static void ResetTestWorld(u8 chapterIndex, enum GradoTestDifficulty diff)
{
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(sBonusApplyCount, 0, sizeof(sBonusApplyCount));
    memset(sLastBonusLevelCount, 0, sizeof(sLastBonusLevelCount));
    gActiveUnit = NULL;
    sSupplyEnabled = 1;
    sAdjacentSupplyPid = 0;
    sDefeatTalkCount = 0;
    sLastDefeatMsg = 0;
    sLastBattleEvent = NULL;
    sTestAutoMenuChoice = GRADO_LEGITIMACY_UNSET;

    gPlaySt.chapterIndex = chapterIndex;
    ApplyTestDifficulty(diff);
    gPlaySt.partyGoldAmount = 1000;
    ResetPermanentFlags();
}

static void ResetChapterOnly(u8 chapterIndex, enum GradoTestDifficulty diff)
{
    int i;

    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    for (i = FACTION_GREEN; i < 0x100; i++)
    {
        sBonusApplyCount[i] = 0;
        sLastBonusLevelCount[i] = 0;
    }
    gPlaySt.chapterIndex = chapterIndex;
    ApplyTestDifficulty(diff);
}

struct Unit * GetUnit(int id)
{
    if (id <= 0 || id >= 0x100)
        return NULL;
    if (id < FACTION_GREEN)
    {
        int idx = id - 1;
        return (idx >= 0 && idx < 62) ? &gUnitArrayBlue[idx] : NULL;
    }
    if (id < FACTION_RED)
    {
        int idx = id - FACTION_GREEN - 1;
        return (idx >= 0 && idx < 20) ? &gUnitArrayGreen[idx] : NULL;
    }
    if (id < FACTION_PURPLE)
    {
        int idx = id - FACTION_RED - 1;
        return (idx >= 0 && idx < 50) ? &gUnitArrayRed[idx] : NULL;
    }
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
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN
            : (faction == FACTION_GREEN) ? FACTION_RED
            : FACTION_PURPLE;
    int i;
    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData == NULL)
        {
            memset(u, 0, sizeof(*u));
            u->index = (u8)i;
            return u;
        }
    }
    return NULL;
}

void ClearUnit(struct Unit * unit)
{
    if (unit != NULL)
        memset(unit, 0, sizeof(*unit));
}

void UnitChangeFaction(struct Unit * unit, int faction)
{
    struct Unit copy;
    struct Unit * dst;

    if (unit == NULL || unit->pCharacterData == NULL)
        return;
    if (UNIT_FACTION(unit) == faction)
        return;
    copy = *unit;
    ClearUnit(unit);
    dst = AllocUnitForFaction(faction);
    EXPECT(dst != NULL);
    copy.index = dst->index;
    *dst = copy;
}

static int TestAutolevelStatIncrease(int growth, int levelCount)
{
    if (levelCount <= 0 || growth <= 0)
        return 0;
    return (growth * levelCount) / 100;
}

void UnitCheckStatCaps(struct Unit * unit)
{
    if (unit->maxHP > UNIT_MHP_MAX(unit))
        unit->maxHP = UNIT_MHP_MAX(unit);
    if (unit->pow > UNIT_POW_MAX(unit))
        unit->pow = UNIT_POW_MAX(unit);
    if (unit->skl > UNIT_SKL_MAX(unit))
        unit->skl = UNIT_SKL_MAX(unit);
    if (unit->spd > UNIT_SPD_MAX(unit))
        unit->spd = UNIT_SPD_MAX(unit);
    if (unit->def > UNIT_DEF_MAX(unit))
        unit->def = UNIT_DEF_MAX(unit);
    if (unit->res > UNIT_RES_MAX(unit))
        unit->res = UNIT_RES_MAX(unit);
    if (unit->lck > UNIT_LCK_MAX(unit))
        unit->lck = UNIT_LCK_MAX(unit);
}

void UnitAutolevelCore(struct Unit * unit, u8 classId, int levelCount)
{
    (void)classId;
    if (levelCount > 0)
    {
        unit->maxHP += TestAutolevelStatIncrease(unit->pClassData->growthHP, levelCount);
        unit->pow   += TestAutolevelStatIncrease(unit->pClassData->growthPow, levelCount);
        unit->skl   += TestAutolevelStatIncrease(unit->pClassData->growthSkl, levelCount);
        unit->spd   += TestAutolevelStatIncrease(unit->pClassData->growthSpd, levelCount);
        unit->def   += TestAutolevelStatIncrease(unit->pClassData->growthDef, levelCount);
        unit->res   += TestAutolevelStatIncrease(unit->pClassData->growthRes, levelCount);
        unit->lck   += TestAutolevelStatIncrease(unit->pClassData->growthLck, levelCount);
    }
}

void UnitAutolevel(struct Unit * unit)
{
    if (UNIT_CATTRIBUTES(unit) & CA_PROMOTED)
        UnitAutolevelCore(unit, unit->pClassData->promotion, 9);
    UnitAutolevelCore(unit, unit->pClassData->number, unit->level - 1);
}

void UnitAutolevelPenalty(struct Unit * unit, u8 classId, int levelCount)
{
    int level = unit->level;

    (void)classId;
    if (levelCount && level > unit->pCharacterData->baseLevel)
    {
        levelCount = level - levelCount;

        unit->maxHP = unit->pCharacterData->baseHP  + unit->pClassData->baseHP;
        unit->pow   = unit->pCharacterData->basePow + unit->pClassData->basePow;
        unit->skl   = unit->pCharacterData->baseSkl + unit->pClassData->baseSkl;
        unit->spd   = unit->pCharacterData->baseSpd + unit->pClassData->baseSpd;
        unit->def   = unit->pCharacterData->baseDef + unit->pClassData->baseDef;
        unit->res   = unit->pCharacterData->baseRes + unit->pClassData->baseRes;
        unit->lck   = unit->pCharacterData->baseLck;

        if (levelCount > unit->pCharacterData->baseLevel)
        {
            unit->level = (s8)levelCount;
            UnitAutolevel(unit);
            unit->level = (s8)level;
        }
    }
}

void UnitApplyBonusLevels(struct Unit * unit, int levelCount)
{
    if (unit == NULL || unit->pCharacterData == NULL || unit->pClassData == NULL)
        return;

    sBonusApplyCount[unit->index]++;
    sLastBonusLevelCount[unit->index] = levelCount;

    if (levelCount && !UNIT_IS_GORGON_EGG(unit))
    {
        if (levelCount > 0)
            UnitAutolevelCore(unit, unit->pClassData->number, levelCount);
        else if (levelCount < 0)
            UnitAutolevelPenalty(unit, unit->pClassData->number, -levelCount);

        UnitCheckStatCaps(unit);
        unit->curHP = (s8)GetUnitMaxHp(unit);
    }
}

struct Unit * LoadUnit(const struct UnitDefinition * d)
{
    int faction;
    struct Unit * u = NULL;
    const struct CharacterData * chr;
    const struct ClassData * cls;
    int k;

    if (d == NULL || d->charIndex == 0)
        return NULL;

    faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE
            : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN
            : FACTION_RED;

    if (faction == FACTION_BLUE)
        u = GetUnitFromCharId(d->charIndex);
    if (u == NULL)
        u = AllocUnitForFaction(faction);
    EXPECT(u != NULL);

    sBonusApplyCount[u->index] = 0;
    sLastBonusLevelCount[u->index] = 0;

    chr = GetCharacterData(d->charIndex);
    EXPECT(chr != NULL);
    cls = GetClassData(d->classIndex != 0 ? d->classIndex : chr->defaultClass);
    EXPECT(cls != NULL);

    u->pCharacterData = chr;
    u->pClassData = cls;
    u->level = d->level;
    u->maxHP = (s8)(chr->baseHP + cls->baseHP);
    u->pow   = (s8)(chr->basePow + cls->basePow);
    u->skl   = (s8)(chr->baseSkl + cls->baseSkl);
    u->spd   = (s8)(chr->baseSpd + cls->baseSpd);
    u->def   = (s8)(chr->baseDef + cls->baseDef);
    u->res   = (s8)(chr->baseRes + cls->baseRes);
    u->lck   = (s8)chr->baseLck;
    u->exp   = (faction == FACTION_BLUE && u->level != UNIT_LEVEL_MAX) ? 0 : UNIT_EXP_DISABLED;

    if (d->autolevel)
    {
        if (faction == FACTION_BLUE || (UNIT_CATTRIBUTES(u) & CA_BOSS) || chr->number < 0x40)
        {
            int delta = u->level - chr->baseLevel;
            if (delta > 0)
            {
                u->maxHP += TestAutolevelStatIncrease(chr->growthHP, delta);
                u->pow   += TestAutolevelStatIncrease(chr->growthPow, delta);
                u->skl   += TestAutolevelStatIncrease(chr->growthSkl, delta);
                u->spd   += TestAutolevelStatIncrease(chr->growthSpd, delta);
                u->def   += TestAutolevelStatIncrease(chr->growthDef, delta);
                u->res   += TestAutolevelStatIncrease(chr->growthRes, delta);
                u->lck   += TestAutolevelStatIncrease(chr->growthLck, delta);
            }
        }
        else
        {
            UnitAutolevel(u);
        }
    }

    UnitCheckStatCaps(u);
    u->curHP = u->maxHP;
    u->xPos = d->xPosition;
    u->yPos = d->yPosition;
    u->ai1 = d->ai[0];
    u->ai2 = d->ai[1];
    for (k = 0; k < 4; k++)
        u->items[k] = d->items[k];
    u->items[4] = 0;
    for (k = 0; k < GetUnitSupporterCount(u); k++)
        u->supports[k] = (u8)GetUnitSupporterInitialExp(u, k);
    if (d->itemDrop)
        u->state |= US_DROP_ITEM;
    u->state &= ~(US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE);
    return u;
}

int LoadUnits(const struct UnitDefinition * defs)
{
    int idx = 0;

    if (defs == NULL)
        return 0;
    while (defs[idx].charIndex != 0)
    {
        LoadUnit(&defs[idx]);
        idx++;
    }
    return idx;
}

static u16 TestUnitLastItem(const struct Unit * u)
{
    int i;
    u16 last = 0;
    for (i = 0; i < 5; i++)
    {
        if (u->items[i] != 0)
            last = u->items[i];
    }
    return last;
}

/* Stubs required by linked providers (bmdifficulty.c, bmmenu.c, native_flags.c). */
bool8 HasConvoyAccess(void)
{
    return sSupplyEnabled ? TRUE : FALSE;
}

static u8 sTestBmMapUnitRows[32][32];
static u8 * sTestBmMapUnitPtrs[32];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
struct Vec2 gBmMapSize = { 16, 12 };

static struct SMSHandle sTestSmsHandles[100];

void RefreshEntityBmMaps(void)
{
    int x, y, i;
    int maxX = (gBmMapSize.x > 0 && gBmMapSize.x <= 32) ? gBmMapSize.x : 32;
    int maxY = (gBmMapSize.y > 0 && gBmMapSize.y <= 32) ? gBmMapSize.y : 32;

    for (y = 0; y < 32; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        for (x = 0; x < 32; x++)
            sTestBmMapUnitRows[y][x] = 0;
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
        if (u->xPos < 0 || u->yPos < 0 || u->xPos >= 16 || u->yPos >= 16)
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

static void RefreshUnitMapGrid(void)
{
    RefreshEntityBmMaps();
    RefreshUnitSprites();
}

u8 MenuAlwaysEnabled(const struct MenuItemDef * def, int number)
{
    (void)def;
    (void)number;
    return MENU_ENABLED;
}

struct MenuProc * StartMenu(const struct MenuDef * def, ProcPtr parent)
{
    (void)parent;
    if (def != NULL && def->menuItems != NULL && sTestAutoMenuChoice != GRADO_LEGITIMACY_UNSET)
    {
        u16 firstMsg = def->menuItems[0].nameMsgId;
        if (firstMsg == GRADO_MSG_CHOICE_CH02_LEGITIMACY_CENTRAL_LABEL)
        {
            int idx = (sTestAutoMenuChoice == GRADO_LEGITIMACY_CENTRAL) ? 0
                    : (sTestAutoMenuChoice == GRADO_LEGITIMACY_COUNCIL) ? 1
                    : 2;
            def->menuItems[idx].onSelected(NULL, NULL);
        }
        else if (firstMsg == GRADO_MSG_CHOICE_CONFIRM_YES)
        {
            def->menuItems[0].onSelected(NULL, NULL);
        }
    }
    return NULL;
}

static int sTestLastFrozenHelpMsgId = 0;
static int sTestFrozenHelpBoxCount = 0;

u8 MenuFrozenHelpBox(struct MenuProc * proc, int msgid)
{
    (void)proc;
    sTestFrozenHelpBoxCount++;
    sTestLastFrozenHelpMsgId = msgid;
    return 0;
}

void StartArmoryScreen(struct Unit * unit, const u16 * list, ProcPtr parent)
{
    (void)unit;
    (void)list;
    (void)parent;
}

static int sTestCallEventCount = 0;
static const u16 * sTestLastCalledEvent = NULL;
static int sTestAutoRunCalledEvents = 0;
static int sTestTileChangeCount = 0;
static u16 sTestLastTileChangeId = 0xFFFF;
static int ExecuteTestEventScript(const EventScr * scr, u16 * msgsOut, int maxMsgs);

void CallEvent(const u16 * events, u8 execType)
{
    (void)execType;
    sTestCallEventCount++;
    sTestLastCalledEvent = events;
    if (sTestAutoRunCalledEvents && events != NULL)
    {
        u16 msgs[16];
        ExecuteTestEventScript((const EventScr *)events, msgs, 16);
    }
}

int GetMapChangeIdAt(int x, int y)
{
    const struct MapChange * mc = (const struct MapChange *)GetChapterMapChangesPointer(gPlaySt.chapterIndex);
    if (mc == NULL)
        return -1;
    while (mc->id >= 0)
    {
        if (x >= mc->xOrigin && x < mc->xOrigin + mc->xSize
            && y >= mc->yOrigin && y < mc->yOrigin + mc->ySize)
            return mc->id;
        mc++;
    }
    return -1;
}

void CallTileChangeEvent(u16 tileChangeIndex)
{
    sTestTileChangeCount++;
    sTestLastTileChangeId = tileChangeIndex;
}

struct ActiveEventRegistry gActiveEventRegistry;
void RefreshAllies(void) {}
int GetConvoyItemSlot(int item) { (void)item; return -1; }
int GetItemIndex(int item) { return item & 0xFF; }
int NextRN_100(void) { return 50; }
int GetUnitLuck(struct Unit * unit) { return unit != NULL ? (int)unit->lck : 0; }
void CallChestOpeningEvent(u16 tileChangeIndex, u16 idr) { (void)tileChangeIndex; (void)idr; }
void StartArmoryScreenOrphaned(struct Unit * unit, u16 * shopItems) { (void)unit; (void)shopItems; }
void StartVendorScreenOrphaned(struct Unit * unit, u16 * shopItems) { (void)unit; (void)shopItems; }
void StartSecretShopScreenOrphaned(struct Unit * unit, u16 * shopItems) { (void)unit; (void)shopItems; }

void SetEventId_08083D80(int eid)
{
    SetFlag(eid);
}

void StartBattleTalk(u16 msg)
{
    sDefeatTalkCount++;
    sLastDefeatMsg = msg;
}

u32 GetBattleMapKind(void)
{
    return 0;
}

void ExpansionBgm_Start(int songId, struct MusicPlayerInfo * player)
{
    (void)songId;
    (void)player;
}

CONST_DATA EventScr EventScr_GameOver[] = {
    0
};

CONST_DATA EventListScr EventScr_CommonPrep[] = {
    0
};

struct LCDControlBuffer gLCDControlBuffer;

void SetBlendConfig(u16 effect, u8 coeffA, u8 coeffB, u8 blendY)
{
    (void)effect;
    (void)coeffA;
    (void)coeffB;
    (void)blendY;
}

bool IsUnitMagicSealed(struct Unit * unit)
{
    (void)unit;
    return FALSE;
}

/* Decode real compiled 32-bit EventListScr words from locationBasedEvents safely on 64-bit hosts. */
int __wrap_GetAvailableTileEventCommand(s8 x, s8 y)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * scr;

    if (grp == NULL || grp->locationBasedEvents == NULL)
        return TILE_COMMAND_NONE;

    scr = grp->locationBasedEvents;
    while ((scr[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(scr[0] & 0xFFFFu);
        u16 flag = (u16)((scr[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL || cmd == EVT_LIST_CMD_SHOP)
        {
            s8 ex = (s8)(scr[2] & 0xFFu);
            s8 ey = (s8)((scr[2] >> 8) & 0xFFu);
            u8 tcmd = (u8)((scr[2] >> 16) & 0xFFu);
            if (ex == x && ey == y && (flag == 0 || !CheckFlag(flag)))
                return tcmd;
        }
        scr += 3;
    }
    return TILE_COMMAND_NONE;
}

static u8 sTestBmMapTerrainRows[32][32];
static u8 * sTestBmMapTerrainPtrs[32];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;

u8 VisitCommandUsability(const struct MenuItemDef * def, int number);
u8 ArmoryCommandUsability(const struct MenuItemDef * def, int number);

/* 32 KiB host SRAM backing real src/bmsave.c + src/bmsave-lib.c + GradoState_LoadNativeSave. */
static u8 sTestSram[CART_SRAM_SIZE];
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sTestGameClock = 1234;
static u32 sTestEventSlotCounter = 0u;
u8 gGenericBuffer[0x2000];
struct GMapData gGMData;
struct Struct030017A0 gDungeonState;

const struct CharacterData * GetCharacterData(int charId)
{
    if (charId <= 0 || charId >= 0x100)
        return NULL;
    return &gCharacterData[charId - 1];
}

const struct ClassData * GetClassData(int classId)
{
    if (classId <= 0 || classId >= 0x100)
        return NULL;
    return &gClassData[classId - 1];
}

void InitUnits(void)
{
    int i;
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));
    for (i = 0; i < 62; i++)
    {
        gUnitArrayBlue[i].index = (u8)(FACTION_BLUE + i + 1);
        gUnitArrayBlue[i].pClassData = &sEmptyClassData;
    }
    for (i = 0; i < 50; i++)
    {
        gUnitArrayRed[i].index = (u8)(FACTION_RED + i + 1);
        gUnitArrayRed[i].pClassData = &sEmptyClassData;
    }
    for (i = 0; i < 20; i++)
    {
        gUnitArrayGreen[i].index = (u8)(FACTION_GREEN + i + 1);
        gUnitArrayGreen[i].pClassData = &sEmptyClassData;
    }
    for (i = 0; i < 5; i++)
    {
        gUnitArrayPurple[i].index = (u8)(FACTION_PURPLE + i + 1);
        gUnitArrayPurple[i].pClassData = &sEmptyClassData;
    }
}

int GetUnitMaxHp(struct Unit * unit)
{
    return (unit != NULL && unit->maxHP > 0) ? unit->maxHP : 20;
}

void SetUnitHp(struct Unit * unit, int value)
{
    if (unit != NULL)
        unit->curHP = (s8)value;
}

static bool TestUnitHasItemId(const struct Unit * unit, int itemId)
{
    int i;
    if (unit == NULL)
        return FALSE;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if ((unit->items[i] & 0xFF) == itemId)
            return TRUE;
    return FALSE;
}

u16 * GetConvoyItemArray(void)
{
    return sTestConvoyItems;
}

struct Trap * GetTrap(int id)
{
    return (id >= 0 && id < 64) ? &sTestTraps[id] : &sTestTraps[0];
}

int StringCompare(const char * a, const char * b)
{
    return strcmp(a, b) == 0;
}

u32 GetGameClock(void) { return (u32)sTestGameClock; }
void SetGameTime(int newTime) { sTestGameClock = newTime; }
void WritePidStats(void * dst) { (void)dst; }
void ReadPidStats(void * src) { (void)src; }
void WriteChapterStats(void * dst) { (void)dst; }
void ReadChapterStats(const void * src) { (void)src; }
void WriteWorldMapStuff(void * dst, void * src) { (void)dst; (void)src; }
void ReadWorldMapStuff(const void * src, void * dst) { (void)src; (void)dst; }
void StoreGMMonsterRnState(void * dst) { (void)dst; }
void LoadGMMonsterRnState(void * src) { (void)src; }
void StoreRNStateToActionStruct(void) {}
void LoadRNStateFromActionStruct(void) {}
void GetForceDisabledMenuItems(u8 list[MENU_OVERRIDE_MAX]) { memset(list, 0, MENU_OVERRIDE_MAX); }
void SetForceDisabledMenuItems(u8 list[MENU_OVERRIDE_MAX]) { (void)list; }
u32 GetEventSlotCounter(void) { return sTestEventSlotCounter; }
void SetEventSlotCounter(u32 v) { sTestEventSlotCounter = v; }
void ExpansionUiPrefs_ApplySaved(void) {}

static void Host_ReadSramFast(void const * src, void * dest, u32 size)
{
    memcpy(dest, src, size);
}

static u32 Host_VerifySramFast(void const * src, void * dest, u32 size)
{
    return (memcmp(src, dest, size) == 0) ? 0u : 1u;
}

static u32 Host_VerifySramValueFast(void const * src, u8 value, u32 size)
{
    const u8 * p = (const u8 *)src;
    u32 i;
    for (i = 0; i < size; i++)
        if (p[i] != value)
            return 1u;
    return 0u;
}

void (*ReadSramFast)(void const * src, void * dest, u32 size) = Host_ReadSramFast;
u32 (*VerifySramFast)(void const * src, void * dest, u32 size) = Host_VerifySramFast;
u32 (*VerifySramValueFast)(void const * src, u8 value, u32 size) = Host_VerifySramValueFast;

void SetSramFastFunc(void)
{
    ReadSramFast = Host_ReadSramFast;
    VerifySramFast = Host_VerifySramFast;
    VerifySramValueFast = Host_VerifySramValueFast;
}

void WriteSramFast(const u8 * src, u8 * dest, u32 size)
{
    memcpy(dest, src, size);
}

u32 WriteAndVerifySramFast(void const * src, void * dest, u32 size)
{
    memcpy(dest, src, size);
    return 0u;
}

u32 ComputeChecksum32(const u32 * buf, int size)
{
    const u16 * p = (const u16 *)buf;
    u16 addAcc = 0;
    u16 xorAcc = 0;
    int i;

    for (i = 0; i + 1 < size; i += 2)
    {
        u16 v = p[i / 2];
        addAcc = (u16)(addAcc + v);
        xorAcc = (u16)(xorAcc ^ v);
    }
    return (u32)addAcc | ((u32)xorAcc << 16);
}

void * __wrap_SramOffsetToAddr(u16 off)
{
    return (void *)(sTestSram + off);
}

u16 __wrap_SramAddrToOffset(void * addr)
{
    return (u16)((u8 *)addr - sTestSram);
}

static void ResetTestSram(void)
{
    struct GlobalSaveInfo info;
    struct ExpansionSaveMeta meta;

    gSram = (struct SaveBlocks *)sTestSram;
    ReadSramFast = Host_ReadSramFast;
    VerifySramFast = Host_VerifySramFast;
    VerifySramValueFast = Host_VerifySramValueFast;

    memset(sTestSram, 0, sizeof(sTestSram));
    gBoolSramWorking = true;
    memset(&info, 0, sizeof(info));
    memcpy(info.name, "AGB-FE9", 8);
    info.magic32 = SAVEMAGIC32;
    info.magic16 = SAVEMAGIC16;
    info.completed = 0;
    info.flag0E_1 = 0;
    info.Eirk_mode_easy = 0;
    info.Eirk_mode_norm = 0;
    info.Eirk_mode_hard = 0;
    info.Ephy_mode_easy = 0;
    info.Ephy_mode_norm = 0;
    info.Ephy_mode_hard = 0;
    info.game_end = 0;
    info.last_game_save_id = SAVE_ID_GAME0;
    info.last_suspend_slot = 0;
    WriteGlobalSaveInfo(&info);

    BuildCurrentExpansionSaveMeta(&meta);
    WriteAndVerifySramFast(&meta, &gSram->expansionSaveMeta, sizeof(meta));
}

struct ExtraMapInfo * gExtraMapInfo = NULL;
const void * gChapterDataAssetTable[0x100] = { 0 };

void CallBattleQuoteEventInBattle(u16 msg)
{
    sDefeatTalkCount++;
    sLastDefeatMsg = msg;
}

void EventEngine_CreateBattle(const u16 * events)
{
    sDefeatTalkCount++;
    sLastBattleEvent = events;
}

int BattleEventEngineExists(void)
{
    return 0;
}

int GetUnitItemSlot(struct Unit * unit, int itemIndex)
{
    (void)unit;
    (void)itemIndex;
    return -1;
}

s8 GetEventTriggerState(u16 eid)
{
    return CheckFlag(eid) ? 1 : 0;
}

void SetCursorMapPosition(int x, int y)
{
    gBmSt.playerCursor.x = (s16)x;
    gBmSt.playerCursor.y = (s16)y;
}

static int CountFactionUnits(int faction, u8 filterPid)
{
    int start = faction + 1;
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN
            : (faction == FACTION_GREEN) ? FACTION_RED
            : FACTION_PURPLE;
    int i;
    int count = 0;

    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & US_DEAD) != 0)
            continue;
        if (filterPid != 0 && u->pCharacterData->number != filterPid)
            continue;
        count++;
    }
    return count;
}

static int CountValidUnitsInAllFactions(void)
{
    return CountFactionUnits(FACTION_BLUE, 0)
         + CountFactionUnits(FACTION_GREEN, 0)
         + CountFactionUnits(FACTION_RED, 0);
}

/* -------------------------------------------------------------------------
 * TEST-CH00-MAIN: opening spawn, boss guard->aggro, fair R1/R2 reinforcements,
 * altar omen, chapter clear, and Easy/Normal/Hard difficulty scaling.
 * ------------------------------------------------------------------------- */
static void RunTestCh00MainAndDifficulty(void)
{
    struct Unit * boss;
    u16 val = 0;

    /* 1. Normal mode CH00 flow */
    ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
    EXPECT(GetROMChapterStruct(CHAPTER_L_PROLOGUE)->goalWindowDataType == GOAL_TYPE_DEFEAT_BOSS);
    EXPECT(GetChapterEventDataPointer(CHAPTER_L_PROLOGUE) == &gGradoCh00Events);

    GradoCh00_InitOpeningState();
    EXPECT(CountFactionUnits(FACTION_BLUE, 0) == 3);   /* Amelia, Duessel, Natasha */
    EXPECT(CountFactionUnits(FACTION_GREEN, 0) == 3);  /* 3 Funeral Cortege NPCs */
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 8);    /* X1..X7 + BOSS-CH00-RAIDER */
    EXPECT(GradoCh00_IsDuesselActive() == 1);

    /* Boss starts with Guard AI (AI_A_03 / AI_B_03) */
    boss = GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER);
    EXPECT(boss != NULL);
    EXPECT(boss->ai1 == AI_A_03 && boss->ai2 == AI_B_03);
    EXPECT(boss->level == 6);

    /* Undamaged boss stays on Guard AI */
    GradoCh00_CheckBossDamagedAggro();
    EXPECT(boss->ai1 == AI_A_03 && boss->ai2 == AI_B_03);

    /* Damaging boss flips AI to active offense (AI_A_00 / AI_B_00) */
    boss->curHP = boss->maxHP - 5;
    GradoCh00_CheckBossDamagedAggro();
    EXPECT(boss->ai1 == AI_A_00 && boss->ai2 == AI_B_00);

    /* Altar omen + reinforce warning flags write cleanly */
    GradoCh00_RecordOmenFlag();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_OMEN, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    GradoCh00_RecordReinforceWarn();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_WARN, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Finite reinforcement waves R1 (+2) & R2 (+2) are idempotent on repeat calls;
     * Regression (4929602076): placing Amelia on an R1 spawn tile must NOT cause overlap! */
    {
        struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        int i, overlaps = 0;
        am->xPos = 12;
        am->yPos = 1;
        GradoCh00_SpawnReinforceWave1();
        EXPECT(CountFactionUnits(FACTION_RED, 0) == 10);
        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * ru = GetUnit(i);
            if (UNIT_IS_VALID(ru) && (ru->state & US_DEAD) == 0
                && ru->xPos == am->xPos && ru->yPos == am->yPos)
                overlaps++;
        }
        EXPECT(overlaps == 0);
        am->xPos = 2;
        am->yPos = 5;
    }
    GradoCh00_SpawnReinforceWave1();
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 10);

    GradoCh00_SpawnReinforceWave2();
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 12);
    GradoCh00_SpawnReinforceWave2();
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 12);

    /* Clear sets FLAG-CH00-CLEAR and validates clean campaign state */
    GradoCh00_RecordClear();
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_CLEAR, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ValidateCampaign() == GRADO_ALLOCATION_VALID);

    /* 2. Easy mode scaling: fewer initial enemies (7 vs 8), Lv 5 boss, R1 delayed to Turn 4 (1 unit), no R2 */
    ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_EASY);
    GradoCh00_InitOpeningState();
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 7);
    boss = GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER);
    EXPECT(boss != NULL && boss->level == 5);
    gPlaySt.chapterTurnNumber = 3;
    GradoCh00_SpawnReinforceWave1();
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 7);
    gPlaySt.chapterTurnNumber = 4;
    GradoCh00_SpawnReinforceWave1();
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 8);
    GradoCh00_SpawnReinforceWave2();
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 8);

    /* 3. Hard mode scaling: R1 spawns 3 units, R2 spawns 3 units */
    ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_HARD);
    GradoCh00_InitOpeningState();
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 8);
    GradoCh00_SpawnReinforceWave1();
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 11);
    GradoCh00_SpawnReinforceWave2();
    EXPECT(CountFactionUnits(FACTION_RED, 0) == 14);
}

/* -------------------------------------------------------------------------
 * TEST-CH00-RETREAT & TEST-CH00-STATE: Amelia leadership/forced-deploy/only-core
 * Game Over, Duessel/Natasha retirement without Game Over, Cortege loss without
 * soft-lock, and Amelia-only convoy usability.
 * ------------------------------------------------------------------------- */
static void RunTestCh00RetreatAndLeadership(void)
{
    struct Unit * u;
    u16 val = 0;

    ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
    GradoCh00_InitOpeningState();

    /* Forced deployment in CH00: Amelia, Duessel, Natasha */
    EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_AMELIA));
    EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_DUESSEL));
    EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_NATASHA));
    EXPECT(!IsCharacterForceDeployed_(GRADO_CHAR_ODO));

    /* Convoy usability via REAL bmmenu.c IsAdjacentForSupply: Amelia or adjacent to Amelia only */
    RefreshUnitMapGrid();
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(SupplyUsability(NULL, 0) == MENU_ENABLED);
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
    /* Move Duessel far from Amelia (2,5) -> NOT adjacent -> MENU_NOTSHOWN */
    gActiveUnit->xPos = 10;
    gActiveUnit->yPos = 10;
    RefreshUnitMapGrid();
    EXPECT(SupplyUsability(NULL, 0) == MENU_NOTSHOWN);
    /* Move Duessel adjacent to Amelia (2,4) -> adjacent -> MENU_ENABLED */
    gActiveUnit->xPos = 2;
    gActiveUnit->yPos = 4;
    RefreshUnitMapGrid();
    EXPECT(SupplyUsability(NULL, 0) == MENU_ENABLED);

    /* Duessel defeat sets GRADO_STATE_RETREAT_DUESSEL and NEVER sets EVFLAG_GAMEOVER */
    DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoCh00_IsDuesselActive() == 0);

    /* Natasha defeat sets GRADO_STATE_RETREAT_NATASHA and NEVER sets EVFLAG_GAMEOVER */
    DisplayDefeatTalkForPid(GRADO_CHAR_NATASHA);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RETREAT_NATASHA, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Partial Cortege loss does not trigger CORTEGE_LOST; losing all 3 sets flag without Game Over */
    for (u = gUnitArrayGreen; u < gUnitArrayGreen + 20; u++)
    {
        if (u->pCharacterData != NULL && u->pCharacterData->number == GRADO_CHAR_CORTEGE)
        {
            u->state |= US_DEAD;
            break;
        }
    }
    GradoCh00_CheckCortegeStatus();
    EXPECT(gEventSlots[EVT_SLOT_C] == 0);
    for (u = gUnitArrayGreen; u < gUnitArrayGreen + 20; u++)
    {
        if (u->pCharacterData != NULL && u->pCharacterData->number == GRADO_CHAR_CORTEGE)
            u->state |= US_DEAD;
    }
    GradoCh00_CheckCortegeStatus();
    EXPECT(gEventSlots[EVT_SLOT_C] == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_CORTEGE_LOST, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));

    /* Regression (4929068974): subsequent post-action checks must clear EVT_SLOT_C to 0
     * even when a prior ASMC left EVT_SLOT_C == 1, so the loss scene never replays. */
    gEventSlots[EVT_SLOT_C] = 1;
    GradoCh00_CheckCortegeStatus();
    EXPECT(gEventSlots[EVT_SLOT_C] == 0);

    /* Only Amelia defeat sets EVFLAG_GAMEOVER */
    DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA);
    EXPECT(CheckFlag(EVFLAG_GAMEOVER));
}

/* -------------------------------------------------------------------------
 * TEST-CH02-MAIN & TEST-CH02-STATE: all three CHOICE-LEGITIMACY outcomes
 * (CENTRAL / COUNCIL / LOCAL) across Easy / Normal / Hard difficulties,
 * 7 nonzero deployment slots, CH-00->CH-02 carryover + Reva spawn,
 * Drus Steel Lance drop order, confirm/back cancel safety, Visit/Armory
 * usability, Civic House trigger flag separation, R1/R2 waves, and Knoll.
 * ------------------------------------------------------------------------- */
static void RunTestCh02ChoiceBranch(u16 choice, int expectGreenAfter, int expectShopTurn, enum GradoTestDifficulty diff)
{
    u16 val = 0;
    int redBefore, redAfter;
    int goldBefore;
    int deployCount = 0;
    const struct UnitDefinition * d;
    struct Unit * drus;
    struct Unit * amelia;
    int isEasy = (diff == GRADO_DIFF_EASY);
    int isHard = (diff == GRADO_DIFF_HARD);
    int expectInitRed = isEasy ? 8 : 9; /* 2 wavering + (3 Easy or 4 Normal/Hard) + 3 Roderich group on Turn 1 */
    int expectR1Delta = (choice == GRADO_LEGITIMACY_CENTRAL || isEasy) ? 1 : (isHard ? 3 : 2);
    int expectR2T4Delta = (choice == GRADO_LEGITIMACY_LOCAL) ? (isHard ? 3 : 2) : 0;
    int expectR2T5Delta = (choice == GRADO_LEGITIMACY_LOCAL && !isEasy) ? (isHard ? 3 : 2) : 0;

    ResetTestWorld(CHAPTER_L_2, diff);
    EXPECT(GetROMChapterStruct(CHAPTER_L_2)->goalWindowDataType == GOAL_TYPE_SEIZE);
    EXPECT(GetChapterEventDataPointer(CHAPTER_L_2) == &gGradoCh02Events);

    /* Regression (4929069046): all 7 CH-02 deployment entries are nonzero before { 0 }. */
    for (d = gGradoCh02Events.playerUnitsInNormal; d->charIndex != 0; d++)
        deployCount++;
    EXPECT(deployCount == 7);

    /* Carry over active CH00 blue trio (with Amelia modified HP to prove no reinit!) */
    GradoCh00_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    amelia->level = 4;
    GradoCh00_RecordClear();
    ResetChapterOnly(CHAPTER_L_2, diff);

    GradoCh02_InitOpeningState();
    /* Regression (4929069155): Reva spawns on CH-00->CH-02 carryover without reinitializing Amelia! */
    EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) != NULL);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_AMELIA)->level == 4);
    EXPECT(CountFactionUnits(FACTION_GREEN, 0) == 3); /* Ingrid, Odo, Perrin */
    EXPECT(CountFactionUnits(FACTION_RED, 0) == expectInitRed);
    EXPECT(GradoCh02_IsIngridAlive() == 1);
    EXPECT(GradoCh02_IsDuesselActive() == 1);
    EXPECT(GradoCh02_IsShopOpen() == 0);

    /* Regression (4929069103): Drus carries ITEM_LANCE_STEEL in last item slot for US_DROP_ITEM! */
    drus = GetUnitFromCharId(GRADO_CHAR_BOSS_CH02_DRUS);
    EXPECT(drus != NULL);
    EXPECT(drus->level == (isEasy ? 7 : 8));
    EXPECT((drus->state & US_DROP_ITEM) != 0);
    EXPECT(TestUnitLastItem(drus) == ITEM_LANCE_STEEL);

    /* Regression (#669): Roderich (13,2) & guards (12,2)/(14,2) appear on Turn 1; Thief X7 uses chest-loot + escape AI. */
    EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) != NULL);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH)->xPos == 13 && GetUnitFromCharId(GRADO_CHAR_RODERICH)->yPos == 2);
    EXPECT(CountFactionUnits(FACTION_RED, GRADO_CHAR_CH02_RODERICH_GUARD) == 2);
    {
        struct Unit * thief = GetUnitFromCharId(GRADO_CHAR_CH02_INGRID_THIEF);
        EXPECT(thief != NULL);
        EXPECT(thief->ai1 == AI_A_06 && thief->ai2 == AI_B_05);
    }

    /* Regression (#669): Civic Hall moved from single-tile Visit (13,5) to one-shot blue-only AREA(9,5,15,8);
     * Armory (1,10) shows greyed-out MENU_DISABLED with dynamic Turn 1/4/5 MenuFrozenHelpBox while closed. */
    {
        int x, y;
        struct MenuItemProc fakeItem;
        for (y = 0; y < 32; y++)
        {
            sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
            for (x = 0; x < 32; x++)
                sTestBmMapTerrainRows[y][x] = 0x17; /* TERRAIN_FLOOR_REGULAR */
        }
        sTestBmMapTerrainRows[10][1] = 0x06; /* TERRAIN_ARMORY */

        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        gActiveUnit->xPos = 13;
        gActiveUnit->yPos = 5;
        EXPECT(VisitCommandUsability(NULL, 0) == MENU_NOTSHOWN);
        gActiveUnit->xPos = 2;
        gActiveUnit->yPos = 10;
        EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_NOTSHOWN);
        gActiveUnit->xPos = 1;
        gActiveUnit->yPos = 10;
        EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_DISABLED);

        memset(&fakeItem, 0, sizeof(fakeItem));
        fakeItem.availability = MENU_DISABLED;
        sTestFrozenHelpBoxCount = 0;
        sTestLastFrozenHelpMsgId = 0;
        EXPECT(ArmoryCommandEffect(NULL, &fakeItem) == MENU_ACT_SND6B);
        EXPECT(sTestFrozenHelpBoxCount == 1);
        EXPECT(sTestLastFrozenHelpMsgId == GRADO_MSG_UI_DESC_CH02_ARMORY_CLOSED_T1);
    }

    /* Seize authority: Amelia AND active Duessel allowed, Natasha rejected */
    EXPECT(CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_AMELIA)));
    EXPECT(CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_DUESSEL)));
    EXPECT(!CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_NATASHA)));

    /* Turn 2: Roderich challenge records flags without duplicating already-present Roderich + 2 guards */
    GradoCh02_RecordRoderichSeenAndOmen();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) != NULL);
    EXPECT(CountFactionUnits(FACTION_RED, 0) == expectInitRed);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_RODERICH_SEEN, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Regression (4929069345): selecting a pending choice then canceling leaves state, garrison, and shop untouched! */
    GradoCh02_SelectPendingLegitimacy(GRADO_LEGITIMACY_CENTRAL);
    EXPECT(GradoCh02_GetPendingLegitimacy() == GRADO_LEGITIMACY_CENTRAL);
    EXPECT(GradoCh02_IsShopOpen() == 0);
    EXPECT(CountFactionUnits(FACTION_GREEN, 0) == 3);
    EXPECT(GradoCh02_ConfirmPendingLegitimacy(FALSE) == 0);
    EXPECT(GradoCh02_GetPendingLegitimacy() == GRADO_LEGITIMACY_UNSET);
    EXPECT(GradoCh02_IsShopOpen() == 0);
    EXPECT(CountFactionUnits(FACTION_GREEN, 0) == 3);
    val = 99;
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_UNSET);

    /* Now select & affirmatively confirm the actual target choice */
    GradoCh02_SelectPendingLegitimacy(choice);
    EXPECT(GradoCh02_ConfirmPendingLegitimacy(TRUE) == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == choice);
    EXPECT(CountFactionUnits(FACTION_GREEN, 0) == expectGreenAfter);

    /* Single-commit idempotency: a second call with a DIFFERENT choice must NOT overwrite! */
    GradoCh02_ApplyLegitimacyChoice(choice == GRADO_LEGITIMACY_CENTRAL ? GRADO_LEGITIMACY_LOCAL : GRADO_LEGITIMACY_CENTRAL);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == choice);

    /* Roderich and both guards unconditionally withdraw (unkillable) */
    GradoCh02_WithdrawRoderichAndGuards();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) == NULL);
    EXPECT(CountFactionUnits(FACTION_RED, GRADO_CHAR_CH02_RODERICH_GUARD) == 0);

    /* Shop opening turn matches choice (CENTRAL: T2 immediate, COUNCIL: T4, LOCAL: T5) + Armory usability flips ENABLED! */
    if (expectShopTurn == 2)
    {
        EXPECT(GradoCh02_IsShopOpen() == 1);
    }
    else
    {
        struct MenuItemProc fakeItem;
        memset(&fakeItem, 0, sizeof(fakeItem));
        fakeItem.availability = MENU_DISABLED;
        sTestFrozenHelpBoxCount = 0;
        sTestLastFrozenHelpMsgId = 0;
        EXPECT(GradoCh02_IsShopOpen() == 0);
        EXPECT(ArmoryCommandEffect(NULL, &fakeItem) == MENU_ACT_SND6B);
        EXPECT(sTestFrozenHelpBoxCount == 1);
        EXPECT(sTestLastFrozenHelpMsgId == (choice == GRADO_LEGITIMACY_LOCAL
            ? GRADO_MSG_UI_DESC_CH02_ARMORY_CLOSED_T5
            : GRADO_MSG_UI_DESC_CH02_ARMORY_CLOSED_T4));
        GradoCh02_TryOpenShopForTurn(3);
        EXPECT(GradoCh02_IsShopOpen() == 0);
        GradoCh02_TryOpenShopForTurn(4);
        EXPECT(GradoCh02_IsShopOpen() == (expectShopTurn <= 4 ? 1 : 0));
        GradoCh02_TryOpenShopForTurn(5);
        EXPECT(GradoCh02_IsShopOpen() == 1);
    }
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    gActiveUnit->xPos = 1;
    gActiveUnit->yPos = 10;
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);

    /* Turn 3 R1 reinforcements (difficulty & choice scaled) */
    redBefore = CountFactionUnits(FACTION_RED, 0);
    GradoCh02_SpawnReinforceWave1();
    redAfter = CountFactionUnits(FACTION_RED, 0);
    EXPECT(redAfter - redBefore == expectR1Delta);

    /* Turn 4 & Turn 5 R2 reinforcements (LOCAL only, difficulty scaled) */
    redBefore = CountFactionUnits(FACTION_RED, 0);
    GradoCh02_SpawnReinforceWave2(4);
    redAfter = CountFactionUnits(FACTION_RED, 0);
    EXPECT(redAfter - redBefore == expectR2T4Delta);

    redBefore = CountFactionUnits(FACTION_RED, 0);
    GradoCh02_SpawnReinforceWave2(5);
    redAfter = CountFactionUnits(FACTION_RED, 0);
    EXPECT(redAfter - redBefore == expectR2T5Delta);

    /* Regression (4929069411): StartEventFromInfo pre-sets House trigger flag EVFLAG_TMP(20)
     * BEFORE executing the script; GrantCivicFunds must still award +500G once! */
    goldBefore = gPlaySt.partyGoldAmount;
    SetFlag(EVFLAG_TMP(20));
    GradoCh02_GrantCivicFunds();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);
    GradoCh02_GrantCivicFunds();
    EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);

    /* Odo & Perrin recruitment converts Green -> Blue and writes permanent flags */
    GradoCh02_RecruitOdo();
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_ODO)) == FACTION_BLUE);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_ODO, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    GradoCh02_RecruitPerrin();
    EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_PERRIN)) == FACTION_BLUE);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_PERRIN, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == 1);

    /* Chapter clear recruits Knoll and validates complete campaign state */
    GradoCh02_RecordClear();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_KNOLL) != NULL);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_KNOLL, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_CLEAR, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ValidateCampaign() == GRADO_ALLOCATION_VALID);

    /*
     * Real native Normal & Suspend save/load round-trip through 32 KiB SRAM (4929890760):
     *   1. Serialize live CH-02 state via real production WriteGameSave(SAVE_ID_GAME0).
     *   2. Zero ALL live RAM globals (gPlaySt, gUnitArrayBlue, gPermanentFlagBits, gChapterFlagBits).
     *   3. Reload via real production GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag)
     *      (which invokes GradoState_PreflightNativeSave + ReadGameSave on real SRAM bytes).
     *   4. Verify every saved unit, gold, chapter index, and M1 campaign flag restored from SRAM.
     *   5. Negative controls: corrupt SRAM checksum (refused as GRADO_STATE_LOAD_INVALID), and zero
     *      saved permanentFlags in SRAM with valid checksum (proves lost flag fails round-trip).
     *   6. Repeat full WriteSuspendSave -> zero ALL live RAM -> GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND)
     *      round-trip verifying both permanent AND chapter flags, plus a lost-gold negative control.
     */
    {
        struct GradoStateLoadDiagnostic diag;
        enum GradoStateLoadResult loadRes;
        u32 savedGold = gPlaySt.partyGoldAmount;
        u16 reloadVal = 0;
        u8 savedSramCopy[CART_SRAM_SIZE];
        struct Unit * uAmelia;
        struct Unit * uKnoll;

        {
            int ui;
            for (ui = 0; ui < 62; ui++)
            {
                gUnitArrayBlue[ui].index = (u8)(ui + 1);
                if (gUnitArrayBlue[ui].pClassData == NULL)
                    gUnitArrayBlue[ui].pClassData = &sEmptyClassData;
            }
            for (ui = 0; ui < 50; ui++)
            {
                gUnitArrayRed[ui].index = (u8)(FACTION_RED + ui + 1);
                if (gUnitArrayRed[ui].pClassData == NULL)
                    gUnitArrayRed[ui].pClassData = &sEmptyClassData;
            }
            for (ui = 0; ui < 20; ui++)
            {
                gUnitArrayGreen[ui].index = (u8)(FACTION_GREEN + ui + 1);
                if (gUnitArrayGreen[ui].pClassData == NULL)
                    gUnitArrayGreen[ui].pClassData = &sEmptyClassData;
            }
        }

        /* Give Amelia a real packed weapon so WriteGameSavePackedUnit / LoadSavedUnit proves item persistence. */
        uAmelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(uAmelia != NULL);
        uAmelia->items[0] = (u16)(ITEM_LANCE_IRON | (45u << 8));

        ResetTestSram();
        WriteGameSave(SAVE_ID_GAME0);

        memcpy(savedSramCopy, sTestSram, sizeof(savedSramCopy));
        memset(&gPlaySt, 0, sizeof(gPlaySt));
        memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));

        EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_UNSET);
        EXPECT(gPlaySt.partyGoldAmount == 0);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL);

        loadRes = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
        EXPECT(loadRes == GRADO_STATE_LOAD_VALID);
        EXPECT(gPlaySt.chapterIndex == CHAPTER_L_2);
        EXPECT(gPlaySt.partyGoldAmount == savedGold);

        uAmelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        uKnoll = GetUnitFromCharId(GRADO_CHAR_KNOLL);
        EXPECT(uAmelia != NULL && uAmelia->pClassData != NULL);
        EXPECT(uKnoll != NULL && uKnoll->pClassData != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_ODO) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_PERRIN) != NULL);
        EXPECT(TestUnitHasItemId(uAmelia, ITEM_LANCE_IRON));

        /* Permanent flags persist across Normal Save (WriteGameSave -> ReadGameSave). */
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
               && reloadVal == choice);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_RODERICH_SEEN, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
               && reloadVal == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_OMEN, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
               && reloadVal == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_SHOP_OPEN, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
               && reloadVal == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_CLEAR, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
               && reloadVal == 1);

        /* Negative control 1a: corrupt SRAM payload -> GradoState_LoadNativeSave refuses as CORRUPT. */
        sTestSram[offsetof(struct SaveBlocks, gameSaveBlocks[0]) + 4] ^= 0xFFu;
        memset(&gPlaySt, 0, sizeof(gPlaySt));
        loadRes = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
        EXPECT(loadRes == GRADO_STATE_LOAD_CORRUPT);

        /* Negative control 1b: drop saved permanent flags in SRAM (recomputing checksum) -> lost value caught! */
        memcpy(sTestSram, savedSramCopy, sizeof(savedSramCopy));
        {
            struct SaveBlockInfo blkInfo;
            memset(&gSram->gameSaveBlocks[0].permanentFlags, 0, sizeof(gSram->gameSaveBlocks[0].permanentFlags));
            ReadSramFast(&gSram->saveBlockInfo[SAVE_ID_GAME0], &blkInfo, sizeof(blkInfo));
            PopulateSaveBlockChecksum(&blkInfo);
            WriteSaveBlockInfo(&blkInfo, SAVE_ID_GAME0);
            memset(&gPlaySt, 0, sizeof(gPlaySt));
            memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
            loadRes = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
            EXPECT(loadRes == GRADO_STATE_LOAD_VALID || loadRes == GRADO_STATE_LOAD_RECOVERY);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &reloadVal) != GRADO_STATE_VALUE_VALID
                   || reloadVal != choice);
        }

        /* Restore clean Normal SRAM & live state, restore chapter-scoped CH-02 flags, then test real Suspend! */
        {
            memcpy(sTestSram, savedSramCopy, sizeof(savedSramCopy));
            loadRes = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
            EXPECT(loadRes == GRADO_STATE_LOAD_VALID);
            GradoState_WriteSymbol(GRADO_FLAG_CH02_CIVIC, CHAPTER_L_2, 1);
            GradoState_WriteSymbol(GRADO_FLAG_CH02_ODO, CHAPTER_L_2, 1);
            GradoState_WriteSymbol(GRADO_FLAG_CH02_PERRIN, CHAPTER_L_2, 1);
            GradoState_WriteSymbol(GRADO_FLAG_CH02_KNOLL, CHAPTER_L_2, 1);
            SetFlag(EVFLAG_TMP(20));

            WriteSuspendSave(SAVE_ID_SUSPEND);
            memcpy(savedSramCopy, sTestSram, sizeof(savedSramCopy));

            memset(&gPlaySt, 0, sizeof(gPlaySt));
            memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
            memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
            memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
            EXPECT(!CheckFlag(EVFLAG_TMP(20)));

            loadRes = GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag);
            EXPECT(loadRes == GRADO_STATE_LOAD_VALID);
            EXPECT(gPlaySt.chapterIndex == CHAPTER_L_2);
            EXPECT(gPlaySt.partyGoldAmount == savedGold);
            EXPECT(CheckFlag(EVFLAG_TMP(20)));
            EXPECT(GetUnitFromCharId(GRADO_CHAR_AMELIA) != NULL);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
                   && reloadVal == choice);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_CIVIC, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
                   && reloadVal == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_ODO, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
                   && reloadVal == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_PERRIN, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
                   && reloadVal == 1);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_KNOLL, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
                   && reloadVal == 1);
            /* Re-running once-only Civic reward after real Suspend reload must NOT double-grant gold! */
            goldBefore = gPlaySt.partyGoldAmount;
            GradoCh02_GrantCivicFunds();
            EXPECT(gPlaySt.partyGoldAmount == goldBefore);

            /* Negative control 2: drop saved partyGoldAmount in Suspend SRAM (recomputing checksum) -> caught! */
            memcpy(sTestSram, savedSramCopy, sizeof(savedSramCopy));
            {
                struct SaveBlockInfo blkInfo;
                int physSus = diag.sourceSlot;
                struct SuspendSaveBlock * susDst = (physSus == SAVE_ID_SUSPEND)
                    ? &gSram->suspendSaveBlocks[0]
                    : &gSram->suspendSaveBlocks[1];
                susDst->playSt.partyGoldAmount = 0;
                ReadSramFast(&gSram->saveBlockInfo[physSus], &blkInfo, sizeof(blkInfo));
                PopulateSaveBlockChecksum(&blkInfo);
                WriteSaveBlockInfo(&blkInfo, physSus);
                memset(&gPlaySt, 0, sizeof(gPlaySt));
                loadRes = GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag);
                EXPECT(loadRes == GRADO_STATE_LOAD_VALID);
                EXPECT(gPlaySt.partyGoldAmount != savedGold);
            }
        }
    }

    /* Regression (4929602026): verify bidirectional Drus battle quotes (Amelia attacking OR defending). */
    {
        extern struct BattleTalkExtEnt gBattleTalkList[];
        const struct BattleTalkExtEnt * ent;
        u16 ameliaAtkMsg = 0, drusAtkMsg = 0, duesselMsg = 0;

        for (ent = gBattleTalkList; ent->pidA != 0xFFFF; ent++)
        {
            if (ent->chapter != CHAPTER_L_2)
                continue;
            if (duesselMsg == 0
                && ((ent->pidA == GRADO_CHAR_DUESSEL && ent->pidB == GRADO_CHAR_BOSS_CH02_DRUS)
                    || (ent->pidA == GRADO_CHAR_BOSS_CH02_DRUS && ent->pidB == GRADO_CHAR_DUESSEL)))
                duesselMsg = ent->msg;
            if (ameliaAtkMsg == 0
                && ((ent->pidA == GRADO_CHAR_AMELIA && ent->pidB == GRADO_CHAR_BOSS_CH02_DRUS)
                    || (ent->pidA == 0 && ent->pidB == GRADO_CHAR_BOSS_CH02_DRUS)))
                ameliaAtkMsg = ent->msg;
            if (drusAtkMsg == 0
                && ((ent->pidA == GRADO_CHAR_BOSS_CH02_DRUS && ent->pidB == GRADO_CHAR_AMELIA)
                    || (ent->pidA == GRADO_CHAR_BOSS_CH02_DRUS && ent->pidB == 0)))
                drusAtkMsg = ent->msg;
        }
        EXPECT(duesselMsg == GRADO_MSG_SCN_CH02_BATTLE_DRUS_DUESSEL);
        EXPECT(ameliaAtkMsg == GRADO_MSG_SCN_CH02_BATTLE_DRUS_OTHER);
        EXPECT(drusAtkMsg == GRADO_MSG_SCN_CH02_BATTLE_DRUS_OTHER);
    }
}

/* -------------------------------------------------------------------------
 * TEST-CH02-RETREAT: pre-retired Duessel/Natasha carry over from CH00,
 * Duessel loses Seize and forced-deploy when retired, Ingrid loss degrades
 * without Game Over, and unset choice safely falls back to COUNCIL on clear.
 * ------------------------------------------------------------------------- */
static void RunTestCh02RetreatAndSoftlockSafety(void)
{
    struct Unit * ingrid;
    u16 val = 0;

    ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
    GradoCh00_InitOpeningState();
    DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
    DisplayDefeatTalkForPid(GRADO_CHAR_NATASHA);
    GradoCh00_RecordClear();

    /* Enter CH02 with both Duessel and Natasha pre-retired */
    ResetChapterOnly(CHAPTER_L_2, GRADO_DIFF_NORMAL);
    GradoCh02_InitOpeningState();
    EXPECT(GradoCh02_IsDuesselActive() == 0);
    EXPECT(!IsCharacterForceDeployed_(GRADO_CHAR_DUESSEL));
    EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_AMELIA));

    /* Retired Duessel cannot seize; Amelia still can */
    EXPECT(CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_AMELIA)));
    EXPECT(!CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_DUESSEL)));

    /* Ingrid defeat degrades ending branch without Game Over */
    ingrid = GetUnitFromCharId(GRADO_CHAR_INGRID);
    EXPECT(ingrid != NULL);
    ingrid->state |= US_DEAD;
    DisplayDefeatTalkForPid(GRADO_CHAR_INGRID);
    GradoCh02_CheckIngridStatus();
    EXPECT(GradoCh02_IsIngridAlive() == 0);
    EXPECT(!CheckFlag(EVFLAG_GAMEOVER));

    /* Skipping/missing choice defaults safely to COUNCIL on chapter clear */
    GradoCh02_RecordClear();
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID
           && val == GRADO_LEGITIMACY_COUNCIL);
    EXPECT(GradoState_ValidateCampaign() == GRADO_ALLOCATION_VALID);
    EXPECT(CountValidUnitsInAllFactions() > 0);
}

/* -------------------------------------------------------------------------
 * Minimal host stubs for providers/chapter_title.c + regressions for
 * 4930959908 (Prep-save/reload stipend), 4930959833 (Grado chapter titles),
 * 4930959962 (Duessel-retired Roderich withdrawal), and 4930960036 (CH-02 ending).
 * ------------------------------------------------------------------------- */
struct Font * gActiveFont = NULL;
u16 Pal_ChapterTitleMain[16] = { 0 };
u16 Pal_ChapterTitleAlt[16] = { 0 };
u8 Img_ChapterTitleBg[32] = { 0 };
u8 Img_ChapterTitleBgAlt[32] = { 0 };
u8 Tsa_ChapterTitleBg[32] = { 0 };
ChapTitle chap_title_data[0x60] = { { 0 } };
u16 gPaletteBuffer[0x200] = { 0 };
s8 sModifiedPalette = 0;
static CONST_DATA u16 sTestPalText[16] = {
    0x7FFF, 0x7FFF, 0x5AD6, 0x294A,
    0x7FFF, 0x6B5A, 0x4A52, 0x2108,
    0x7FFF, 0x7E10, 0x6940, 0x3800,
    0x7FFF, 0x3FE0, 0x2680, 0x1140,
};
static int sLastTitleMsgId = -1;
static struct Font sTestSavedFont;

int GradoChapterTitle_RenderToBuffer(u32 * dst64Tiles, u32 titleId);

extern CONST_DATA struct ChapterEventGroup gGradoCh02Events;

void CopyToPaletteBuffer(const void * src, int b, int size)
{
    if (src != NULL && b >= 0 && size > 0 && (size_t)((b >> 1) + (size >> 1)) <= 0x200u)
    {
        memcpy(gPaletteBuffer + (b >> 1), src, (size_t)size);
        sModifiedPalette = 1;
    }
}
void Decompress(const void * src, void * dst) { (void)src; (void)dst; }
void CpuSet(const void * src, void * dst, u32 mode) { (void)src; (void)dst; (void)mode; }
int MakeNewItem(int item) { return item & 0xFF; }
bool UnitAddItem(struct Unit * unit, int item)
{
    int i;
    if (unit == NULL || item == 0)
        return FALSE;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
    {
        if (unit->items[i] == 0)
        {
            unit->items[i] = (u16)item;
            return TRUE;
        }
    }
    return FALSE;
}

static int CountUnitItemId(const struct Unit * unit, int itemId)
{
    int i;
    int count = 0;
    if (unit == NULL)
        return 0;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if ((unit->items[i] & 0xFF) == itemId)
            count++;
    return count;
}

static int CountConvoyItemId(int itemId)
{
    int i;
    int count = 0;
    for (i = 0; i < 200; i++)
        if ((sTestConvoyItems[i] & 0xFF) == itemId)
            count++;
    return count;
}

static int sTestGiveItemCount = 0;
static int sTestGiveItemOverflowCount = 0;
static u16 sTestLastMsgBeforeGiveItem = 0;
static int sTestLastCamCount = 0;
static int sTestLastCumoCount = 0;
static int sTestLastMoveCount = 0;
static int sTestLastDisaCount = 0;
struct TestRecordedMove {
    u16 selector;
    u8 resolvedCharId;
    u8 srcX;
    u8 srcY;
    u8 dstX;
    u8 dstY;
};
static struct TestRecordedMove sTestLastMoves[8];
static u16 sTestLastDisaChars[8];

static void TestGiveItemToUnitOrConvoy(struct Unit * target, u16 item)
{
    int made = MakeNewItem(item);
    sTestGiveItemCount++;
    if (target == NULL || made == 0)
        return;
    if (!UnitAddItem(target, made))
    {
        int i;
        sTestGiveItemOverflowCount++;
        for (i = 0; i < 200; i++)
        {
            if (sTestConvoyItems[i] == 0)
            {
                sTestConvoyItems[i] = (u16)made;
                break;
            }
        }
    }
}
void CallARM_FillTileRect(u16 * tilemap, const void * tsa, int tileref)
{
    (void)tilemap; (void)tsa; (void)tileref;
}
int GetPlayChapterId(u32 chIndex) { return (int)chIndex; }
int GetNextUnclearedNode(struct GMapData * data) { (void)data; return -1; }
const u8 gWMMonsterSpawnLocations[1] = { 0 };
const u8 gWMMonsterSpawnsSize = 0;

char * GetStringFromIndex(int index)
{
    sLastTitleMsgId = index;
    if (index == GRADO_MSG_UI_TITLE_CH_00)
        return "Prologue: Funeral of an Empire";
    if (index == GRADO_MSG_UI_TITLE_CH_02)
        return "Ch.2: An Empire Without an Emperor";
    return "Other";
}

void InitTextFont(struct Font * font, void * vramDest, int chr, int palid)
{
    font->vramDest = vramDest;
    font->palid = palid;
    font->tileref = (u16)chr;
    font->chr_counter = 0;
    gActiveFont = font;
    /* Mirror real src/fontgrp.c:InitTextFont -> InitSystemTextFont palette upload. */
    ApplyPalette(sTestPalText, palid);
    PAL_COLOR(palid, 0) = 0;
}

void SetTextFont(struct Font * font)
{
    gActiveFont = font;
}

void InitText(struct Text * th, int tileWidth)
{
    memset(th, 0, sizeof(*th));
    th->tile_width = (u8)tileWidth;
    if (gActiveFont != NULL && gActiveFont->vramDest != NULL)
        memset(gActiveFont->vramDest, 0, (size_t)tileWidth * 64u);
}

int GetStringTextCenteredPos(int x, const char * str)
{
    int len = 0;
    const char * p = str;

    while (*p != '\0')
    {
        if (*p == ' ' || *p == '.' || *p == ':' || *p == 'i' || *p == 'l' || *p == 'I')
            len += 3;
        else
            len += 5;
        p++;
    }
    return (x > len) ? ((x - len) / 2) : 0;
}

void Text_InsertDrawString(struct Text * th, int x, int colorId, const char * str)
{
    u32 * scratch = (u32 *)gActiveFont->vramDest;
    int col;

    (void)colorId;
    EXPECT(th->tile_width == 24);
    EXPECT(x >= 0 && x < th->tile_width * 8);
    /* Synthesize distinct 2bpp-expanded system-font nibbles (1=midtone, 2=white, 3=outline)
     * across columns determined by x and string length so remapping & tile layout are proven. */
    col = x / 8;
    if (col < th->tile_width)
    {
        scratch[col * 16 + 2] = 0x32103210u ^ (u32)(str[0] & 0x3u);
        scratch[col * 16 + 10] = 0x01230123u;
    }
}

static int FindEventWord(const EventScr * scr, EventScr targetWord, int startIdx)
{
    int i;
    EventScr endWord = _EvtArg0(EV_CMD_END, 2, 0, 0);
    for (i = startIdx; i < 512; i++)
    {
        if (scr[i] == endWord)
            break;
        if (scr[i] == targetWord)
            return i;
    }
    return -1;
}

static int FindEventTextShow(const EventScr * scr, u16 targetMsg, int startIdx)
{
    return FindEventWord(scr, _EvtArg0(EV_CMD_DISPLAYTEXT, 2, EVSUBCMD_TEXTSHOW, targetMsg), startIdx);
}

static int FindEventAsmc(const EventScr * scr, const void * fnPtr, int startIdx)
{
    int i;
    EventScr asmcWord = _EvtAutoCmdLen4(EV_CMD_ASMC);
    EventScr endWord = _EvtArg0(EV_CMD_END, 2, 0, 0);
    for (i = startIdx; i < 512; i++)
    {
        if (scr[i] == endWord)
            break;
        if (scr[i] == asmcWord && scr[i + 1] == (EventScr)(uintptr_t)fnPtr)
            return i;
    }
    return -1;
}

static int FindEventLabel(const EventScr * scr, u16 labelId)
{
    return FindEventWord(scr, _EvtArg0(EV_CMD_LABEL, 2, 0, labelId), 0);
}

/* Deterministic bytecode interpreter for compiled EventScr scripts on host. */
static int ExecuteTestEventScript(const EventScr * scr, u16 * msgsOut, int maxMsgs)
{
    int pc = 0;
    int steps = 0;
    int msgCount = 0;

    sTestLastMsgBeforeGiveItem = 0;
    sTestLastCamCount = 0;
    sTestLastCumoCount = 0;
    sTestLastMoveCount = 0;
    sTestLastDisaCount = 0;

    while (steps < 1024)
    {
        EventScr word = scr[pc];
        u8 cmd = (u8)((word >> 8) & 0xFFu);
        u8 lenHalf = (u8)((word >> 4) & 0xFu);
        u8 sub = (u8)(word & 0xFu);
        u16 arg0 = (u16)((word >> 16) & 0xFFFFu);
        int stride = (lenHalf >= 2) ? (lenHalf / 2) : 1;

        steps++;
        gEventSlots[0] = 0;

        if (cmd == EV_CMD_END)
            break;

        if (cmd == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            EXPECT(msgCount < maxMsgs);
            msgsOut[msgCount++] = arg0;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_ASMC)
        {
            void (*fn)(void) = (void (*)(void))(uintptr_t)scr[pc + 1];
            EXPECT(fn != NULL);
            fn();
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_SVAL)
        {
            EXPECT(arg0 < EVENT_SLOT_COUNT);
            gEventSlots[arg0] = scr[pc + 1];
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_EVSET)
        {
            if (sub == EVSUBCMD_ENUT)
                SetFlag(arg0);
            else if (sub == EVSUBCMD_ENUF)
                ClearFlag(arg0);
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_EVCHECK && sub == EVSUBCMD_CHECK_EVBIT)
        {
            gEventSlots[EVT_SLOT_C] = 0;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_GOTO)
        {
            int target = FindEventLabel(scr, arg0);
            EXPECT(target >= 0);
            pc = target + 1;
            continue;
        }

        if (cmd == EV_CMD_BRANCH)
        {
            u16 s1 = (u16)(scr[pc + 1] & 0xFFFFu);
            u16 s2 = (u16)((scr[pc + 1] >> 16) & 0xFFFFu);
            int take = 0;
            EXPECT(s1 < EVENT_SLOT_COUNT && s2 < EVENT_SLOT_COUNT);
            if (sub == EVSUBCMD_BEQ)
                take = (gEventSlots[s1] == gEventSlots[s2]);
            else if (sub == EVSUBCMD_BNE)
                take = (gEventSlots[s1] != gEventSlots[s2]);
            if (take)
            {
                int target = FindEventLabel(scr, arg0);
                EXPECT(target >= 0);
                pc = target + 1;
            }
            else
            {
                pc += stride;
            }
            continue;
        }

        if (cmd == EV_CMD_CHECKSTATE && sub == EVSUBCMD_CHECK_EXISTS)
        {
            gEventSlots[EVT_SLOT_C] = (GetUnitFromCharId(arg0) != NULL) ? 1u : 0u;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_CAMERACONTROL)
        {
            sTestLastCamCount++;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_DISPLAYCURSOR && sub != EVSUBCMD_CURE)
        {
            sTestLastCumoCount++;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_MOVEUNIT)
        {
            u32 params = (stride >= 2) ? scr[pc + 1] : 0u;
            u16 sel = (u16)(params & 0xFFFFu);
            u8 dstX = (u8)((params >> 16) & 0xFFu);
            u8 dstY = (u8)((params >> 24) & 0xFFu);
            struct Unit * moved = NULL;
            u8 srcX = 0xFFu, srcY = 0xFFu, cid = 0u;

            if (sel == (u16)CHAR_EVT_POSITION_AT_SLOTB)
            {
                int sx = (int)(gEventSlots[EVT_SLOT_B] & 0xFFFFu);
                int sy = (int)((gEventSlots[EVT_SLOT_B] >> 16) & 0xFFFFu);
                int ui;
                srcX = (u8)sx;
                srcY = (u8)sy;
                for (ui = 1; ui < 0xC0; ui++)
                {
                    struct Unit * cand = GetUnit(ui);
                    if (UNIT_IS_VALID(cand) && !(cand->state & US_DEAD) && cand->xPos == sx && cand->yPos == sy)
                    {
                        moved = cand;
                        break;
                    }
                }
            }
            else
            {
                moved = GetUnitFromCharId(sel);
                if (moved != NULL)
                {
                    srcX = (u8)moved->xPos;
                    srcY = (u8)moved->yPos;
                }
            }
            if (moved != NULL)
            {
                cid = moved->pCharacterData->number;
                moved->xPos = (s8)dstX;
                moved->yPos = (s8)dstY;
            }
            if (sTestLastMoveCount < 8)
            {
                sTestLastMoves[sTestLastMoveCount].selector = sel;
                sTestLastMoves[sTestLastMoveCount].resolvedCharId = cid;
                sTestLastMoves[sTestLastMoveCount].srcX = srcX;
                sTestLastMoves[sTestLastMoveCount].srcY = srcY;
                sTestLastMoves[sTestLastMoveCount].dstX = dstX;
                sTestLastMoves[sTestLastMoveCount].dstY = dstY;
            }
            sTestLastMoveCount++;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_CHANGESTATE && sub == EVSUBCMD_DISA)
        {
            struct Unit * u = GetUnitFromCharId(arg0);
            if (u != NULL)
                ClearUnit(u);
            if (sTestLastDisaCount < 8)
                sTestLastDisaChars[sTestLastDisaCount] = arg0;
            sTestLastDisaCount++;
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTO)
        {
            struct Unit * target = NULL;
            sTestLastMsgBeforeGiveItem = (msgCount > 0) ? msgsOut[msgCount - 1] : 0;
            if ((s16)arg0 == CHAR_EVT_ACTIVE_UNIT)
                target = gActiveUnit;
            else if (arg0 == CHAR_EVT_PLAYER_LEADER)
                target = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            else
                target = GetUnitFromCharId(arg0);
            TestGiveItemToUnitOrConvoy(target, (u16)gEventSlots[EVT_SLOT_3]);
            pc += stride;
            continue;
        }

        if (cmd == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTOMAIN)
        {
            struct Unit * target = NULL;
            if ((s16)arg0 == CHAR_EVT_ACTIVE_UNIT)
                target = gActiveUnit;
            else if (arg0 == CHAR_EVT_PLAYER_LEADER)
                target = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            else
                target = GetUnitFromCharId(arg0);
            EXPECT(target != NULL && UNIT_FACTION(target) == FACTION_BLUE);
            gPlaySt.partyGoldAmount += gEventSlots[EVT_SLOT_3];
            pc += stride;
            continue;
        }

        pc += stride;
    }

    EXPECT(steps < 1024);
    return msgCount;
}

static void RunTestRound5Regressions(void)
{
    /* 1. Regression (4930959908): Prep-screen save & reload must NOT double-grant 1,500G! */
    {
        struct GradoStateLoadDiagnostic diag;
        enum GradoStateLoadResult loadRes;
        int ui;

        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        gPlaySt.partyGoldAmount = 0;
        GradoCh02_InitOpeningState();
        EXPECT(gPlaySt.partyGoldAmount == 1500);
        EXPECT(CheckFlag(EVFLAG_TMP(14)));

        /* Enter Prep screen -> FE8 sets PLAY_FLAG_PREPSCREEN and saves via WriteGameSave. */
        gPlaySt.chapterStateBits |= PLAY_FLAG_PREPSCREEN;
        for (ui = 0; ui < 62; ui++)
        {
            gUnitArrayBlue[ui].index = (u8)(ui + 1);
            if (gUnitArrayBlue[ui].pClassData == NULL)
                gUnitArrayBlue[ui].pClassData = &sEmptyClassData;
        }
        ResetTestSram();
        WriteGameSave(SAVE_ID_GAME0);

        /* Reload Prep save: FE8 clears chapter flags and replays EventScr_GradoCh02_Opening. */
        memset(&gPlaySt, 0, sizeof(gPlaySt));
        memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        loadRes = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
        EXPECT(loadRes == GRADO_STATE_LOAD_VALID);
        EXPECT((gPlaySt.chapterStateBits & PLAY_FLAG_PREPSCREEN) != 0);
        EXPECT(!CheckFlag(EVFLAG_TMP(14)));
        EXPECT(gPlaySt.partyGoldAmount == 1500);

        GradoCh02_InitOpeningState();
        EXPECT(gPlaySt.partyGoldAmount == 1500);
        EXPECT(CheckFlag(EVFLAG_TMP(14)));
    }

    /* 2. Regression (4930959833): Grado chapter titles render localized Grado text instead of stock bitmaps. */
    {
        u32 bufCh00[64 * 8];
        u32 bufCh02[64 * 8];
        int i, nz00 = 0, nz02 = 0;

        gActiveFont = &sTestSavedFont;
        sLastTitleMsgId = -1;
        EXPECT(GradoChapterTitle_RenderToBuffer(bufCh00, 0) == TRUE);
        EXPECT(sLastTitleMsgId == GRADO_MSG_UI_TITLE_CH_00);
        EXPECT(gActiveFont == &sTestSavedFont);

        sLastTitleMsgId = -1;
        EXPECT(GradoChapterTitle_RenderToBuffer(bufCh02, 2) == TRUE);
        EXPECT(sLastTitleMsgId == GRADO_MSG_UI_TITLE_CH_02);
        EXPECT(gActiveFont == &sTestSavedFont);

        /* Non-Grado chapter title ID falls back to native stock path. */
        EXPECT(GradoChapterTitle_RenderToBuffer(bufCh00, 22) == FALSE);

        /* Tile 0 (col 0 top) and Tile 32 (col 0 bottom) must remain strictly blank for BG_Fill. */
        for (i = 0; i < 8; i++)
        {
            EXPECT(bufCh00[i] == 0 && bufCh00[32 * 8 + i] == 0);
            EXPECT(bufCh02[i] == 0 && bufCh02[32 * 8 + i] == 0);
        }
        for (i = 0; i < 64 * 8; i++)
        {
            int px;
            if (bufCh00[i] != 0)
                nz00++;
            if (bufCh02[i] != 0)
                nz02++;
            /* Every non-zero pixel must be mapped onto Pal_ChapterTitleMain {1, 3, 6}. */
            for (px = 0; px < 8; px++)
            {
                u32 nib = (bufCh00[i] >> (px * 4)) & 0xFu;
                EXPECT(nib == 0 || nib == 1 || nib == 3 || nib == 6);
            }
        }
        EXPECT(nz00 > 0 && nz02 > 0);
        EXPECT(memcmp(bufCh00, bufCh02, sizeof(bufCh00)) != 0);
    }

    /* 3. Regressions (4930959962 & 4930960036): verify CH-02 withdrawal Duessel-absent branch
     *    and complete CH-02 ending segment order in the compiled event tables! */
    {
        const EventListScr * turnList = (const EventListScr *)gGradoCh02Events.turnBasedEvents;
        const EventScr * turn2Scr = (const EventScr *)(uintptr_t)turnList[1];
        const EventScr * endScr = (const EventScr *)gGradoCh02Events.endingSceneEvents;
        int idxActiveW, idxNarW, idxWithdraw;
        int idxKnoll3, idxKnollNotice, idxDecree1, idxDuAct, idxDuRet, idxIngrid, idxAmeliaEnd;

        /* 4930959962: both Duessel-active dialogue and narration-only withdrawal precede WithdrawRoderichAndGuards. */
        idxActiveW = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_RODERICH_WITHDRAW, 0);
        idxNarW = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_RODERICH_WITHDRAW_NARRATION, 0);
        idxWithdraw = FindEventAsmc(turn2Scr, (const void *)GradoCh02_WithdrawRoderichAndGuards, 0);
        EXPECT(idxActiveW >= 0 && idxNarW > idxActiveW && idxWithdraw > idxNarW);

        /* 4930960036: all previously omitted CH-02 ending segments are wired in exact narrative order. */
        idxKnoll3 = FindEventTextShow(endScr, GRADO_MSG_SCN_CH02_END_KNOLL_PART3, 0);
        idxKnollNotice = FindEventTextShow(endScr, GRADO_MSG_SCN_CH02_END_KNOLL_RECRUIT_NOTICE, 0);
        idxDecree1 = FindEventTextShow(endScr, GRADO_MSG_SCN_CH02_END_01_PART1, 0);
        idxDuAct = FindEventTextShow(endScr, GRADO_MSG_SCN_CH02_END_01_DUESSEL_ACTIVE, 0);
        idxDuRet = FindEventTextShow(endScr, GRADO_MSG_SCN_CH02_END_01_DUESSEL_RETIRED, 0);
        idxIngrid = FindEventTextShow(endScr, GRADO_MSG_SCN_CH02_END_01_INGRID_ALIVE_CENTRAL, 0);
        idxAmeliaEnd = FindEventTextShow(endScr, GRADO_MSG_SCN_CH02_END_01_PART10, 0);
        EXPECT(idxKnoll3 > 0);
        EXPECT(idxKnollNotice > idxKnoll3);
        EXPECT(idxDecree1 > idxKnollNotice);
        EXPECT(idxDuAct > idxDecree1);
        EXPECT(idxDuRet > idxDuAct);
        EXPECT(idxIngrid > idxDuRet);
        EXPECT(idxAmeliaEnd > idxIngrid);
    }
}

static void RunTestRound6Regressions(void)
{
    /* 1. Regression (4933158490): CH-00 and CH-02 Amelia defeat entries bind conditional
     *    .event scripts that play PART1 + DUESSEL_PRESENT iff Duessel is active, and
     *    preserve EVFLAG_GAMEOVER in both Duessel-active and Duessel-retired cases! */
    {
        static const struct {
            u8 chapter;
            const EventScr * expectEvent;
            u16 part1Msg;
            u16 duesselMsg;
        } kCases[2] = {
            {
                CHAPTER_L_PROLOGUE,
                EventScr_GradoCh00_GameOverAmelia,
                GRADO_MSG_SCN_CH00_GAMEOVER_AMELIA_PART1,
                GRADO_MSG_SCN_CH00_GAMEOVER_AMELIA_DUESSEL_PRESENT,
            },
            {
                CHAPTER_L_2,
                EventScr_GradoCh02_GameOverAmelia,
                GRADO_MSG_SCN_CH02_GAMEOVER_AMELIA_PART1,
                GRADO_MSG_SCN_CH02_GAMEOVER_AMELIA_DUESSEL_PRESENT,
            },
        };
        int ci;

        for (ci = 0; ci < 2; ci++)
        {
            u16 msgs[8];
            int n;
            struct DefeatTalkEnt * ent;

            /* Case A: Duessel active -> PART1 then DUESSEL_PRESENT, plus EVFLAG_GAMEOVER. */
            ResetTestWorld(kCases[ci].chapter, GRADO_DIFF_NORMAL);
            if (kCases[ci].chapter == CHAPTER_L_PROLOGUE)
                GradoCh00_InitOpeningState();
            else
                GradoCh02_InitOpeningState();

            ent = GetDefeatTalkEntry(GRADO_CHAR_AMELIA);
            EXPECT(ent != NULL);
            EXPECT(ent->flag == EVFLAG_GAMEOVER);
            EXPECT(ent->msg == 0);
            EXPECT(ent->event == kCases[ci].expectEvent);
            EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_AMELIA) == 1);

            DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA);
            EXPECT(CheckFlag(EVFLAG_GAMEOVER));
            EXPECT(sLastBattleEvent == (const u16 *)kCases[ci].expectEvent);

            ClearFlag(EVFLAG_GAMEOVER);
            n = ExecuteTestEventScript((const EventScr *)sLastBattleEvent, msgs, 8);
            EXPECT(n == 2);
            EXPECT(msgs[0] == kCases[ci].part1Msg);
            EXPECT(msgs[1] == kCases[ci].duesselMsg);
            EXPECT(CheckFlag(EVFLAG_GAMEOVER));

            /* Case B: Duessel retired -> PART1 only (no DUESSEL_PRESENT), still EVFLAG_GAMEOVER. */
            ResetTestWorld(kCases[ci].chapter, GRADO_DIFF_NORMAL);
            if (kCases[ci].chapter == CHAPTER_L_PROLOGUE)
                GradoCh00_InitOpeningState();
            else
                GradoCh02_InitOpeningState();
            DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
            EXPECT(!CheckFlag(EVFLAG_GAMEOVER));

            sLastBattleEvent = NULL;
            DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA);
            EXPECT(CheckFlag(EVFLAG_GAMEOVER));
            EXPECT(sLastBattleEvent == (const u16 *)kCases[ci].expectEvent);

            ClearFlag(EVFLAG_GAMEOVER);
            n = ExecuteTestEventScript((const EventScr *)sLastBattleEvent, msgs, 8);
            EXPECT(n == 1);
            EXPECT(msgs[0] == kCases[ci].part1Msg);
            EXPECT(CheckFlag(EVFLAG_GAMEOVER));
        }
    }

    /* 2. Regression (4933158595): CH-00 clear writes persistent GRADO_FLAG_CH00_CLEAR and
     *    GRADO_FLAG_CH00_OMEN (even without optional altar trigger) surviving real Normal
     *    WriteGameSave -> wipe RAM -> GradoState_LoadNativeSave, while GRADO_FLAG_CH00_CORTEGE_LOST
     *    remains CH-00 chapter-scoped (flag 8) and does not persist across Normal save/reload. */
    {
        struct GradoStateLoadDiagnostic diag;
        enum GradoStateLoadResult loadRes;
        struct Unit * u;
        u16 val = 0;
        int ui;

        ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
        GradoCh00_InitOpeningState();
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_CLEAR, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_OMEN, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 0);

        for (u = gUnitArrayGreen; u < gUnitArrayGreen + 20; u++)
        {
            if (u->pCharacterData != NULL && u->pCharacterData->number == GRADO_CHAR_CORTEGE)
                u->state |= US_DEAD;
        }
        GradoCh00_CheckCortegeStatus();
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_CORTEGE_LOST, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        GradoCh00_RecordClear();
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_CLEAR, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_OMEN, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        for (ui = 0; ui < 62; ui++)
        {
            gUnitArrayBlue[ui].index = (u8)(ui + 1);
            if (gUnitArrayBlue[ui].pClassData == NULL)
                gUnitArrayBlue[ui].pClassData = &sEmptyClassData;
        }
        ResetTestSram();
        WriteGameSave(SAVE_ID_GAME0);

        memset(&gPlaySt, 0, sizeof(gPlaySt));
        memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));

        loadRes = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
        EXPECT(loadRes == GRADO_STATE_LOAD_VALID);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_CLEAR, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_OMEN, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_CORTEGE_LOST, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 0);
    }

    /* 3. Regressions (4933158704 & 4933158787): verify all 4 challenge/prelude segments and
     *    all 4 Local/Council Duessel outcome continuations are wired in exact order in
     *    EventScr_GradoCh02_Turn2RoderichAndChoice AND execute the exact matching active/retired
     *    sequence at runtime! */
    {
        const EventListScr * turnList = (const EventListScr *)gGradoCh02Events.turnBasedEvents;
        const EventScr * turn2Scr = (const EventScr *)(uintptr_t)turnList[1];
        int idxPart3, idxChAct2, idxChRet2, idxOmen;
        int idxPre1, idxPreAct, idxPreRet, idxSkipLock;
        int idxLoc, idxLocAct, idxLocRet, idxCou, idxCouAct, idxCouRet, idxWithdraw;
        int duesselRetired, branchIdx;

        idxPart3 = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_PART3, 0);
        idxChAct2 = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_DUESSEL_ACTIVE_2, 0);
        idxChRet2 = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_DUESSEL_RETIRED_2, 0);
        idxOmen = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_OMEN_OATH, 0);
        idxPre1 = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_PART1, 0);
        idxPreAct = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_DUESSEL_ACTIVE, 0);
        idxPreRet = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_DUESSEL_RETIRED, 0);
        idxSkipLock = FindEventWord(turn2Scr, _EvtArg0(EV_CMD_EVBITMODIFY, 2, 0, 0x1), 0);

        EXPECT(idxPart3 > 0);
        EXPECT(idxChAct2 > idxPart3);
        EXPECT(idxChRet2 > idxChAct2);
        EXPECT(idxOmen > idxChRet2);
        EXPECT(idxPre1 > idxOmen);
        EXPECT(idxPreAct > idxPre1);
        EXPECT(idxPreRet > idxPreAct);
        EXPECT(idxSkipLock > idxPreRet);

        idxLoc = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_LOCAL, 0);
        idxLocAct = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_LOCAL_DUESSEL_ACTIVE, 0);
        idxLocRet = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_LOCAL_DUESSEL_RETIRED, 0);
        idxCou = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_COUNCIL, 0);
        idxCouAct = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_COUNCIL_DUESSEL_ACTIVE, 0);
        idxCouRet = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_COUNCIL_DUESSEL_RETIRED, 0);
        idxWithdraw = FindEventTextShow(turn2Scr, GRADO_MSG_SCN_CH02_RODERICH_WITHDRAW, 0);

        EXPECT(idxLoc > idxSkipLock);
        EXPECT(idxLocAct > idxLoc);
        EXPECT(idxLocRet > idxLocAct);
        EXPECT(idxCou > idxLocRet);
        EXPECT(idxCouAct > idxCou);
        EXPECT(idxCouRet > idxCouAct);
        EXPECT(idxWithdraw > idxCouRet);

        for (duesselRetired = 0; duesselRetired <= 1; duesselRetired++)
        {
            static const u16 kChoices[2] = { GRADO_LEGITIMACY_LOCAL, GRADO_LEGITIMACY_COUNCIL };
            for (branchIdx = 0; branchIdx < 2; branchIdx++)
            {
                u16 msgs[16];
                u16 ch = kChoices[branchIdx];
                int n;

                ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
                GradoCh02_InitOpeningState();
                if (duesselRetired)
                    DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);

                sTestAutoMenuChoice = ch;
                n = ExecuteTestEventScript(turn2Scr, msgs, 16);
                sTestAutoMenuChoice = GRADO_LEGITIMACY_UNSET;

                EXPECT(n == 10);
                EXPECT(msgs[0] == (duesselRetired
                    ? GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_DUESSEL_RETIRED
                    : GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_DUESSEL_ACTIVE));
                EXPECT(msgs[1] == GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_PART3);
                EXPECT(msgs[2] == (duesselRetired
                    ? GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_DUESSEL_RETIRED_2
                    : GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_DUESSEL_ACTIVE_2));
                EXPECT(msgs[3] == GRADO_MSG_SCN_CH02_OMEN_OATH);
                EXPECT(msgs[4] == GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_PART1);
                EXPECT(msgs[5] == (duesselRetired
                    ? GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_DUESSEL_RETIRED
                    : GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_DUESSEL_ACTIVE));
                EXPECT(msgs[6] == (ch == GRADO_LEGITIMACY_LOCAL
                    ? GRADO_MSG_CHOICE_CH02_LEGITIMACY_LOCAL_CONFIRM
                    : GRADO_MSG_CHOICE_CH02_LEGITIMACY_COUNCIL_CONFIRM));
                EXPECT(msgs[7] == (ch == GRADO_LEGITIMACY_LOCAL
                    ? GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_LOCAL
                    : GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_COUNCIL));
                EXPECT(msgs[8] == (ch == GRADO_LEGITIMACY_LOCAL
                    ? (duesselRetired
                        ? GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_LOCAL_DUESSEL_RETIRED
                        : GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_LOCAL_DUESSEL_ACTIVE)
                    : (duesselRetired
                        ? GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_COUNCIL_DUESSEL_RETIRED
                        : GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_COUNCIL_DUESSEL_ACTIVE)));
                EXPECT(msgs[9] == (duesselRetired
                    ? GRADO_MSG_SCN_CH02_RODERICH_WITHDRAW_NARRATION
                    : GRADO_MSG_SCN_CH02_RODERICH_WITHDRAW));
            }
        }
    }
}

static void RunTestRound7Regressions(void)
{
    /* 1. Regression (4933582968): EventScr_GradoCh00_Opening must display
     *    GRADO_MSG_SCN_CH00_OPEN_01_OBJECTIVE_NOTICE via TUTORIALTEXTBOXSTART
     *    before handing control to the player! */
    {
        const EventScr * openScr = (const EventScr *)gGradoCh00Events.beginningSceneEvents;
        const EventScr tutStartWords[] = { TUTORIALTEXTBOXSTART };
        int idxOpen, idxTut, idxNotice;
        u16 msgs[8];
        int n;

        idxOpen = FindEventTextShow(openScr, GRADO_MSG_SCN_CH00_OPEN_01, 0);
        idxNotice = FindEventTextShow(openScr, GRADO_MSG_SCN_CH00_OPEN_01_OBJECTIVE_NOTICE, 0);
        idxTut = FindEventWord(openScr, tutStartWords[0], idxOpen + 1);
        EXPECT(idxOpen >= 0);
        EXPECT(idxTut > idxOpen);
        EXPECT(idxNotice == idxTut + 1);

        ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
        n = ExecuteTestEventScript(openScr, msgs, 8);
        EXPECT(n == 2);
        EXPECT(msgs[0] == GRADO_MSG_SCN_CH00_OPEN_01);
        EXPECT(msgs[1] == GRADO_MSG_SCN_CH00_OPEN_01_OBJECTIVE_NOTICE);
    }

    /* 2. Regression (4933583041): EventScr_GradoCh02_Ending must play the complete
     *    SCN-WM-CH02 interlude before MNC2(CHAPTER_L_3), preserving active/retired
     *    Duessel and Local-legitimacy variants across all 6 state combinations! */
    {
        const EventScr * endScr = (const EventScr *)gGradoCh02Events.endingSceneEvents;
        const EventScr mnc2Words[] = { MNC2(CHAPTER_L_3) };
        int idxEnd10, idxWm1, idxWmAct1, idxWmRet1, idxWm4, idxWmAct2, idxWmRet2, idxWmLoc, idxMnc2;
        int duesselRetired, legIdx;
        static const u16 kLegChoices[3] = {
            GRADO_LEGITIMACY_CENTRAL,
            GRADO_LEGITIMACY_COUNCIL,
            GRADO_LEGITIMACY_LOCAL,
        };

        idxEnd10 = FindEventTextShow(endScr, GRADO_MSG_SCN_CH02_END_01_PART10, 0);
        idxWm1 = FindEventTextShow(endScr, GRADO_MSG_SCN_WM_CH02_PART1, idxEnd10 + 1);
        idxWmAct1 = FindEventTextShow(endScr, GRADO_MSG_SCN_WM_CH02_DUESSEL_ACTIVE, idxWm1 + 1);
        idxWmRet1 = FindEventTextShow(endScr, GRADO_MSG_SCN_WM_CH02_DUESSEL_RETIRED, idxWmAct1 + 1);
        idxWm4 = FindEventTextShow(endScr, GRADO_MSG_SCN_WM_CH02_PART4, idxWmRet1 + 1);
        idxWmAct2 = FindEventTextShow(endScr, GRADO_MSG_SCN_WM_CH02_DUESSEL_ACTIVE_2, idxWm4 + 1);
        idxWmRet2 = FindEventTextShow(endScr, GRADO_MSG_SCN_WM_CH02_DUESSEL_RETIRED_2, idxWmAct2 + 1);
        idxWmLoc = FindEventTextShow(endScr, GRADO_MSG_SCN_WM_CH02_LOCAL, idxWmRet2 + 1);
        idxMnc2 = FindEventWord(endScr, mnc2Words[0], idxWmLoc + 1);
        EXPECT(idxEnd10 > 0);
        EXPECT(idxWm1 > idxEnd10);
        EXPECT(idxWmAct1 > idxWm1);
        EXPECT(idxWmRet1 > idxWmAct1);
        EXPECT(idxWm4 > idxWmRet1);
        EXPECT(idxWmAct2 > idxWm4);
        EXPECT(idxWmRet2 > idxWmAct2);
        EXPECT(idxWmLoc > idxWmRet2);
        EXPECT(idxMnc2 > idxWmLoc);

        for (duesselRetired = 0; duesselRetired <= 1; duesselRetired++)
        {
            for (legIdx = 0; legIdx < 3; legIdx++)
            {
                u16 msgs[20];
                u16 leg = kLegChoices[legIdx];
                int n;
                int expectedCount = (leg == GRADO_LEGITIMACY_LOCAL) ? 12 : 11;

                ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
                GradoCh02_InitOpeningState();
                if (duesselRetired)
                    DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
                GradoCh02_ApplyLegitimacyChoice(leg);

                n = ExecuteTestEventScript(endScr, msgs, 20);
                EXPECT(n == expectedCount);
                EXPECT(msgs[6] == GRADO_MSG_SCN_CH02_END_01_PART10);
                EXPECT(msgs[7] == GRADO_MSG_SCN_WM_CH02_PART1);
                EXPECT(msgs[8] == (duesselRetired
                    ? GRADO_MSG_SCN_WM_CH02_DUESSEL_RETIRED
                    : GRADO_MSG_SCN_WM_CH02_DUESSEL_ACTIVE));
                EXPECT(msgs[9] == GRADO_MSG_SCN_WM_CH02_PART4);
                EXPECT(msgs[10] == (duesselRetired
                    ? GRADO_MSG_SCN_WM_CH02_DUESSEL_RETIRED_2
                    : GRADO_MSG_SCN_WM_CH02_DUESSEL_ACTIVE_2));
                if (leg == GRADO_LEGITIMACY_LOCAL)
                    EXPECT(msgs[11] == GRADO_MSG_SCN_WM_CH02_LOCAL);
            }
        }
    }
}

static struct Unit * FindRedUnitAt(int x, int y, u8 pid, u8 classId)
{
    int i;
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u) || (u->state & US_DEAD) != 0)
            continue;
        if (pid != 0 && u->pCharacterData->number != pid)
            continue;
        if (classId != 0 && u->pClassData->number != classId)
            continue;
        if (x >= 0 && u->xPos != x)
            continue;
        if (y >= 0 && u->yPos != y)
            continue;
        return u;
    }
    return NULL;
}

static void ExpectAllEnemiesAdjustedOnce(int expectedLevelCount)
{
    int i;
    int redChecked = 0;

    for (i = 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u) || (u->state & US_DEAD) != 0)
            continue;
        if (UNIT_FACTION(u) == FACTION_RED && u->pCharacterData->number >= 0x3C)
        {
            EXPECT(sBonusApplyCount[u->index] == 1);
            EXPECT(sLastBonusLevelCount[u->index] == expectedLevelCount);
            EXPECT(u->curHP == u->maxHP);
            redChecked++;
        }
        else
        {
            EXPECT(sBonusApplyCount[u->index] == 0);
        }
    }
    EXPECT(redChecked > 0);
}

static void RunTestRound8Regressions(void)
{
    /* 1. Regression (4934275410): every compiled gCharacterData[] support link is strictly
     *    reciprocal (no asymmetric vanilla FE8 leftovers that could cause out-of-bounds
     *    supports[-1] writes overwriting unit->exp in real src/bmreliance.c). */
    {
        int cid, turn, owners = 0;
        struct Unit * amelia;
        struct Unit * reva;
        struct Unit * duessel;
        struct Unit * odo;
        struct Unit * perrin;
        struct SupportBonuses bonuses;

        for (cid = 1; cid <= 255; cid++)
        {
            const struct SupportData * sd = GetCharacterData(cid)->pSupportData;
            if (sd != NULL)
            {
                int k;
                owners++;
                EXPECT(sd->supportCount > 0 && sd->supportCount <= UNIT_SUPPORT_MAX_COUNT);
                for (k = 0; k < sd->supportCount; k++)
                {
                    u8 partner = sd->characters[k];
                    const struct SupportData * psd = GetCharacterData(partner)->pSupportData;
                    int j, foundBack = 0;
                    EXPECT(partner != 0 && partner != (u8)cid && psd != NULL);
                    for (j = 0; j < psd->supportCount; j++)
                    {
                        if (psd->characters[j] == (u8)cid)
                        {
                            foundBack = 1;
                            break;
                        }
                    }
                    EXPECT(foundBack == 1);
                }
            }
        }
        EXPECT(owners == 26);

        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        GradoCh02_InitOpeningState();
        GradoCh02_RecruitOdo();
        GradoCh02_RecruitPerrin();

        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        reva = GetUnitFromCharId(GRADO_CHAR_REVA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        odo = GetUnitFromCharId(GRADO_CHAR_ODO);
        perrin = GetUnitFromCharId(GRADO_CHAR_PERRIN);
        EXPECT(amelia != NULL && reva != NULL && duessel != NULL && odo != NULL && perrin != NULL);

        /* Place Reva and Duessel directly adjacent to Amelia, and Odo adjacent to Perrin. */
        amelia->xPos = 5; amelia->yPos = 10;
        reva->xPos   = 6; reva->yPos   = 10;
        duessel->xPos = 4; duessel->yPos = 10;
        odo->xPos    = 3; odo->yPos    = 10;
        perrin->xPos = 3; perrin->yPos = 9;
        reva->exp = 42;
        amelia->exp = 17;
        odo->exp = 33;
        perrin->exp = 29;

        InitUnitsupports(amelia);
        InitUnitsupports(reva);
        InitUnitsupports(duessel);
        InitUnitsupports(odo);
        InitUnitsupports(perrin);
        EXPECT(reva->exp == 42 && amelia->exp == 17 && odo->exp == 33 && perrin->exp == 29);

        for (turn = 2; turn <= 60; turn++)
        {
            gPlaySt.chapterTurnNumber = (u16)turn;
            ProcessTurnSupportExp();
        }
        /* Strict reciprocity guarantees zero out-of-bounds supports[-1] writes into unit->exp. */
        EXPECT(reva->exp == 42 && amelia->exp == 17 && odo->exp == 33 && perrin->exp == 29);
        /* Authored reciprocal Grado pairs link cleanly; non-paired Odo-Perrin stays -1. */
        EXPECT(GetUnitSupporterCount(amelia) == 5);
        EXPECT(GetUnitSupporterCount(reva) == 3);
        EXPECT(GetUnitSupporterNum(amelia, GRADO_CHAR_REVA) >= 0);
        EXPECT(GetUnitSupporterNum(reva, GRADO_CHAR_AMELIA) >= 0);
        EXPECT(GetUnitSupporterNum(odo, GRADO_CHAR_PERRIN) == -1);
        EXPECT(GetUnitSupporterNum(perrin, GRADO_CHAR_ODO) == -1);
        EXPECT(GetUnitSupportBonuses(amelia, &bonuses) >= 0);
        EXPECT(GetUnitSupportBonuses(reva, &bonuses) >= 0);
    }

    /* 2. Regression (4934275503): campaign difficulty predicate matches FE8 New Game
     *    (Easy: controller==0 && !HARD; Normal: controller!=0 && !HARD; Hard: HARD),
     *    never keying Easy off PLAY_FLAG_TUTORIAL. */
    {
        ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_EASY);
        EXPECT(gPlaySt.config.controller == 0 && (gPlaySt.chapterStateBits & PLAY_FLAG_HARD) == 0);
        EXPECT(Grado_IsEasyMode() == 1 && Grado_IsHardMode() == 0);

        ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
        EXPECT(gPlaySt.config.controller == 1 && (gPlaySt.chapterStateBits & PLAY_FLAG_HARD) == 0);
        EXPECT(Grado_IsEasyMode() == 0 && Grado_IsHardMode() == 0);

        /* PLAY_FLAG_TUTORIAL with controller==1 must stay Normal (NOT Easy)! */
        gPlaySt.chapterStateBits |= PLAY_FLAG_TUTORIAL;
        EXPECT(Grado_IsEasyMode() == 0 && Grado_IsHardMode() == 0);
        GradoCh00_InitOpeningState();
        EXPECT(CountFactionUnits(FACTION_RED, 0) == 8);
        gPlaySt.chapterTurnNumber = 3;
        GradoCh00_SpawnReinforceWave1();
        EXPECT(CountFactionUnits(FACTION_RED, 0) == 10);

        /* Same in CH-02: controller==1 + PLAY_FLAG_TUTORIAL -> Normal 9 initial red enemies (incl. Turn-1 Roderich group). */
        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        gPlaySt.chapterStateBits |= PLAY_FLAG_TUTORIAL;
        GradoCh02_InitOpeningState();
        EXPECT(CountFactionUnits(FACTION_RED, 0) == 9);

        /* Hard wins even if controller==0 (matching src/eventscr.c:LoadUnit_0). */
        ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_HARD);
        EXPECT(Grado_IsEasyMode() == 0 && Grado_IsHardMode() == 1);
        gPlaySt.config.controller = 0;
        EXPECT(Grado_IsEasyMode() == 0 && Grado_IsHardMode() == 1);
    }

    /* 3. Regression (4934275567): CH-00 and CH-02 initial enemy formations AND
     *    Grado_LoadUnitsSafe reinforcements apply chapter difficulty bonus/malus
     *    EXACTLY ONCE and produce real Easy < Normal < Hard enemy stats. */
    {
        struct Unit * u;
        int ch00X4Hp[3], ch00X4Pow[3];
        int ch00BossHp[3], ch00BossPow[3];
        int ch00R1Hp[3], ch00R1Pow[3];
        int ch02WavHp[3], ch02WavPow[3];
        int ch02DrusHp[3];
        int ch02R1Hp[3], ch02R1Pow[3];
        int ch02R2Hp[3], ch02R2Pow[3];
        int d;
        static const enum GradoTestDifficulty kDiffs[3] = {
            GRADO_DIFF_EASY, GRADO_DIFF_NORMAL, GRADO_DIFF_HARD
        };
        static const int kExpectDelta[3] = { -2, 0, 2 };

        for (d = 0; d < 3; d++)
        {
            struct Unit * am;

            /* CH-00 initial enemies + occupied-tile safe-offset R1 + R2 */
            ResetTestWorld(CHAPTER_L_PROLOGUE, kDiffs[d]);
            GradoCh00_InitOpeningState();
            ExpectAllEnemiesAdjustedOnce(kExpectDelta[d]);

            u = FindRedUnitAt(12, 6, GRADO_CHAR_CH00_FLAG_RAIDER, CLASS_FIGHTER);
            EXPECT(u != NULL);
            ch00X4Hp[d] = u->maxHP;
            ch00X4Pow[d] = u->pow;

            u = GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER);
            EXPECT(u != NULL);
            ch00BossHp[d] = u->maxHP;
            ch00BossPow[d] = u->pow;

            /* Re-invoking InitOpeningState must never double-apply enemy bonuses! */
            GradoCh00_InitOpeningState();
            ExpectAllEnemiesAdjustedOnce(kExpectDelta[d]);
            EXPECT(GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER)->maxHP == ch00BossHp[d]);

            /* Spawn R1 with Amelia blocking (12,1) so safe-offset path is exercised! */
            am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            am->xPos = 12;
            am->yPos = 1;
            gPlaySt.chapterTurnNumber = 4;
            GradoCh00_SpawnReinforceWave1();
            ExpectAllEnemiesAdjustedOnce(kExpectDelta[d]);
            /* Last spawned R1 Fighter sits at a shifted tile adjacent to (12,1). */
            u = NULL;
            {
                int i;
                for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
                {
                    struct Unit * cand = GetUnit(i);
                    if (UNIT_IS_VALID(cand) && cand->pCharacterData->number == GRADO_CHAR_CH00_FLAG_RAIDER
                        && cand->yPos <= 2)
                    {
                        u = cand;
                        break;
                    }
                }
            }
            EXPECT(u != NULL);
            EXPECT(!(u->xPos == 12 && u->yPos == 1));
            ch00R1Hp[d] = u->maxHP;
            ch00R1Pow[d] = u->pow;

            GradoCh00_SpawnReinforceWave2();
            ExpectAllEnemiesAdjustedOnce(kExpectDelta[d]);

            /* CH-02 initial enemies (including shared Wavering X3) + safe-offset R1 + LOCAL R2 */
            ResetTestWorld(CHAPTER_L_2, kDiffs[d]);
            GradoCh02_InitOpeningState();
            ExpectAllEnemiesAdjustedOnce(kExpectDelta[d]);

            u = FindRedUnitAt(9, 4, GRADO_CHAR_CH02_WAVERING_GARRISON, CLASS_SOLDIER);
            EXPECT(u != NULL);
            ch02WavHp[d] = u->maxHP;
            ch02WavPow[d] = u->pow;

            u = GetUnitFromCharId(GRADO_CHAR_BOSS_CH02_DRUS);
            EXPECT(u != NULL);
            ch02DrusHp[d] = u->maxHP;

            /* Re-invoking InitOpeningState must never double-apply enemy bonuses! */
            GradoCh02_InitOpeningState();
            ExpectAllEnemiesAdjustedOnce(kExpectDelta[d]);
            EXPECT(GetUnitFromCharId(GRADO_CHAR_BOSS_CH02_DRUS)->maxHP == ch02DrusHp[d]);

            /* Choose LOCAL so R2 spawns on Turn 4 across all 3 difficulties. */
            GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_LOCAL);

            /* Block (14,11) with Amelia to exercise safe-offset R1 reinforcement loading. */
            am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            am->xPos = 14;
            am->yPos = 11;
            GradoCh02_SpawnReinforceWave1();
            ExpectAllEnemiesAdjustedOnce(kExpectDelta[d]);
            u = FindRedUnitAt(-1, -1, GRADO_CHAR_CH02_RIOT_BRIGAND, CLASS_BRIGAND);
            EXPECT(u != NULL);
            EXPECT(!(u->xPos == 14 && u->yPos == 11));
            ch02R1Hp[d] = u->maxHP;
            ch02R1Pow[d] = u->pow;

            GradoCh02_SpawnReinforceWave2(4);
            ExpectAllEnemiesAdjustedOnce(kExpectDelta[d]);
            u = FindRedUnitAt(0, 10, GRADO_CHAR_CH02_RIOT_BRIGAND, CLASS_BRIGAND);
            EXPECT(u != NULL);
            ch02R2Hp[d] = u->maxHP;
            ch02R2Pow[d] = u->pow;
        }

        /* CH-00 strict stat scaling: Easy < Normal < Hard (and Boss Normal < Hard) */
        EXPECT(ch00X4Hp[GRADO_DIFF_EASY] < ch00X4Hp[GRADO_DIFF_NORMAL]);
        EXPECT(ch00X4Hp[GRADO_DIFF_NORMAL] < ch00X4Hp[GRADO_DIFF_HARD]);
        EXPECT(ch00X4Pow[GRADO_DIFF_EASY] < ch00X4Pow[GRADO_DIFF_NORMAL]);
        EXPECT(ch00X4Pow[GRADO_DIFF_NORMAL] < ch00X4Pow[GRADO_DIFF_HARD]);
        EXPECT(ch00BossHp[GRADO_DIFF_NORMAL] < ch00BossHp[GRADO_DIFF_HARD]);
        EXPECT(ch00BossPow[GRADO_DIFF_NORMAL] < ch00BossPow[GRADO_DIFF_HARD]);
        EXPECT(ch00R1Hp[GRADO_DIFF_EASY] <= ch00R1Hp[GRADO_DIFF_NORMAL]);
        EXPECT(ch00R1Hp[GRADO_DIFF_NORMAL] < ch00R1Hp[GRADO_DIFF_HARD]);
        EXPECT(ch00R1Pow[GRADO_DIFF_NORMAL] < ch00R1Pow[GRADO_DIFF_HARD]);

        /* CH-02 strict stat scaling on IDENTICAL UnitDefinitions (Wavering X3, R1, R2) & Drus! */
        EXPECT(ch02WavHp[GRADO_DIFF_EASY] < ch02WavHp[GRADO_DIFF_NORMAL]);
        EXPECT(ch02WavHp[GRADO_DIFF_NORMAL] < ch02WavHp[GRADO_DIFF_HARD]);
        EXPECT(ch02WavPow[GRADO_DIFF_EASY] < ch02WavPow[GRADO_DIFF_NORMAL]);
        EXPECT(ch02WavPow[GRADO_DIFF_NORMAL] < ch02WavPow[GRADO_DIFF_HARD]);
        EXPECT(ch02DrusHp[GRADO_DIFF_NORMAL] < ch02DrusHp[GRADO_DIFF_HARD]);
        EXPECT(ch02R1Hp[GRADO_DIFF_EASY] < ch02R1Hp[GRADO_DIFF_NORMAL]);
        EXPECT(ch02R1Hp[GRADO_DIFF_NORMAL] < ch02R1Hp[GRADO_DIFF_HARD]);
        EXPECT(ch02R1Pow[GRADO_DIFF_EASY] < ch02R1Pow[GRADO_DIFF_NORMAL]);
        EXPECT(ch02R1Pow[GRADO_DIFF_NORMAL] < ch02R1Pow[GRADO_DIFF_HARD]);
        EXPECT(ch02R2Hp[GRADO_DIFF_EASY] < ch02R2Hp[GRADO_DIFF_NORMAL]);
        EXPECT(ch02R2Hp[GRADO_DIFF_NORMAL] < ch02R2Hp[GRADO_DIFF_HARD]);
        EXPECT(ch02R2Pow[GRADO_DIFF_EASY] < ch02R2Pow[GRADO_DIFF_NORMAL]);
        EXPECT(ch02R2Pow[GRADO_DIFF_NORMAL] < ch02R2Pow[GRADO_DIFF_HARD]);
    }
}

static void RunTestRound9Regressions(void)
{
    /* 1. Regression (4934926747): GradoChapterTitle_RenderToBuffer must preserve
     *    gPaletteBuffer[0..15] (ChapterIntro lens-flare palette) and sModifiedPalette
     *    around InitTextFont's Pal_Text upload in both sync=0 and sync=1 states. */
    {
        static const u32 kTitles[2] = { 0u, 2u };
        static const s8 kSyncStates[2] = { 0, 1 };
        int ti, si, i;

        for (ti = 0; ti < 2; ti++)
        {
            for (si = 0; si < 2; si++)
            {
                u32 buf[64 * 8];
                u16 expectedPal[32];

                for (i = 0; i < 16; i++)
                {
                    gPaletteBuffer[i] = (u16)(0x1234u + (u16)i);
                    expectedPal[i] = (u16)(0x1234u + (u16)i);
                }
                for (i = 16; i < 32; i++)
                {
                    gPaletteBuffer[i] = (u16)(0x5678u + (u16)(i - 16));
                    expectedPal[i] = (u16)(0x5678u + (u16)(i - 16));
                }
                sModifiedPalette = kSyncStates[si];
                gActiveFont = &sTestSavedFont;

                EXPECT(GradoChapterTitle_RenderToBuffer(buf, kTitles[ti]) == TRUE);
                EXPECT(memcmp(gPaletteBuffer, expectedPal, sizeof(expectedPal)) == 0);
                EXPECT(sModifiedPalette == kSyncStates[si]);
                EXPECT(gActiveFont == &sTestSavedFont);
            }
        }
    }

    /* 2. Regression (4934926884): CH-02 Duessel defeat event selects Ingrid-alive
     *    vs Ingrid-absent retreat quote at runtime while preserving retirement state
     *    (GRADO_STATE_RETREAT_DUESSEL = 1) and never setting EVFLAG_GAMEOVER. */
    {
        struct DefeatTalkEnt * ent;
        struct Unit * ingrid;
        u16 msgs[8];
        u16 val = 0;
        int n;

        /* Case A: Ingrid alive -> plays GRADO_MSG_SCN_CH02_RETREAT_DUESSEL. */
        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        GradoCh02_InitOpeningState();
        EXPECT(GradoCh02_IsIngridAlive() == TRUE);

        ent = GetDefeatTalkEntry(GRADO_CHAR_DUESSEL);
        EXPECT(ent != NULL);
        EXPECT(ent->flag == 0);
        EXPECT(ent->msg == 0);
        EXPECT(ent->event == EventScr_GradoCh02_RetreatDuessel);
        EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_DUESSEL) == 1);

        sLastBattleEvent = NULL;
        DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh02_RetreatDuessel);

        n = ExecuteTestEventScript((const EventScr *)sLastBattleEvent, msgs, 8);
        EXPECT(n == 1);
        EXPECT(msgs[0] == GRADO_MSG_SCN_CH02_RETREAT_DUESSEL);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));

        /* Case B: Ingrid killed (US_DEAD) before Duessel -> plays INGRID_ABSENT variant. */
        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        GradoCh02_InitOpeningState();
        ingrid = GetUnitFromCharId(GRADO_CHAR_INGRID);
        EXPECT(ingrid != NULL);
        ingrid->state |= US_DEAD;
        GradoCh02_CheckIngridStatus();
        EXPECT(GradoCh02_IsIngridAlive() == FALSE);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));

        val = 0;
        sLastBattleEvent = NULL;
        DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh02_RetreatDuessel);

        n = ExecuteTestEventScript((const EventScr *)sLastBattleEvent, msgs, 8);
        EXPECT(n == 1);
        EXPECT(msgs[0] == GRADO_MSG_SCN_CH02_RETREAT_DUESSEL_INGRID_ABSENT);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));

        /* Case C: Ingrid unit absent (cleared) -> plays INGRID_ABSENT variant. */
        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        GradoCh02_InitOpeningState();
        ingrid = GetUnitFromCharId(GRADO_CHAR_INGRID);
        EXPECT(ingrid != NULL);
        ClearUnit(ingrid);
        EXPECT(GradoCh02_IsIngridAlive() == FALSE);

        val = 0;
        sLastBattleEvent = NULL;
        DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(sLastBattleEvent == (const u16 *)EventScr_GradoCh02_RetreatDuessel);

        n = ExecuteTestEventScript((const EventScr *)sLastBattleEvent, msgs, 8);
        EXPECT(n == 1);
        EXPECT(msgs[0] == GRADO_MSG_SCN_CH02_RETREAT_DUESSEL_INGRID_ABSENT);
        EXPECT(!CheckFlag(EVFLAG_GAMEOVER));

        /* Control: CH-00 Duessel defeat still uses GRADO_MSG_SCN_CH00_RETREAT_DUESSEL. */
        ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
        GradoCh00_InitOpeningState();
        ent = GetDefeatTalkEntry(GRADO_CHAR_DUESSEL);
        EXPECT(ent != NULL && ent->flag == 0 && ent->msg == GRADO_MSG_SCN_CH00_RETREAT_DUESSEL);
    }
}

/* -------------------------------------------------------------------------
 * PR #541 Review 6400325988 (4969258790): With Duessel retired on Normal and
 * Council/Local legitimacy routes (Knoll not yet recruited), Odo brings a
 * usable anti-armor Heavy Spear (WPN_EXP_D, also stocked at Capital Armory)
 * so base-stat Odo/Perrin defeat throne Drus before Amelia seizes (14,1).
 * ------------------------------------------------------------------------- */
static void RunTestRound10RetiredDuesselDrusDefeat(void)
{
    static const int kRoutes[2] = { GRADO_LEGITIMACY_COUNCIL, GRADO_LEGITIMACY_LOCAL };
    int r;

    for (r = 0; r < 2; r++)
    {
        struct Unit * amelia;
        struct Unit * odo;
        struct Unit * perrin;
        struct Unit * drus;
        int armoryHasHeavySpear = 0;
        int i;

        ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
        GradoCh00_InitOpeningState();
        DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
        GradoCh00_RecordClear();

        ResetChapterOnly(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        GradoCh02_InitOpeningState();
        GradoCh02_ApplyLegitimacyChoice(kRoutes[r]);

        EXPECT(GradoCh02_IsDuesselActive() == FALSE);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_KNOLL) == NULL);

        /* Amelia recruits Odo and Perrin without Duessel. */
        GradoCh02_RecruitOdo();
        GradoCh02_RecruitPerrin();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        odo = GetUnitFromCharId(GRADO_CHAR_ODO);
        perrin = GetUnitFromCharId(GRADO_CHAR_PERRIN);
        drus = GetUnitFromCharId(GRADO_CHAR_BOSS_CH02_DRUS);
        EXPECT(amelia != NULL && odo != NULL && perrin != NULL && drus != NULL);

        /* Odo carries Iron Lance (slot 0) + Heavy Spear (slot 1), and Armory stocks Heavy Spear. */
        {
            const u16 * armory = GradoCh02_GetArmoryItems();

            EXPECT(odo->items[0] == ITEM_LANCE_IRON);
            EXPECT(TestUnitHasItemId(odo, ITEM_LANCE_HEAVYSPEAR));
            for (i = 0; armory[i] != ITEM_NONE; i++)
            {
                if (armory[i] == ITEM_LANCE_HEAVYSPEAR)
                    armoryHasHeavySpear = 1;
            }
            EXPECT(armoryHasHeavySpear == 1);
        }

        /* Defeat Drus on Throne (14,1), verify throne clears and Amelia seizes to finish CH-02. */
        drus->curHP = 0;
        drus->state |= US_DEAD;
        ClearUnit(drus);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_BOSS_CH02_DRUS) == NULL);

        amelia->xPos = 14;
        amelia->yPos = 1;
        EXPECT(CanUnitSeize(amelia) == TRUE);
        GradoCh02_RecordClear();
        GradoCh02_RecruitKnollAtEnd();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_KNOLL) != NULL);
    }
}

/* Issue #567 behavioral EventScr tests:
 *  (1) CH-00 EventScr_GradoCh00_Ending Cortege survivor reward tiers (0, 1, 2, 3 survivors)
 *      plus convoy overflow when Amelia's 5-slot inventory is full.
 *  (2) CH-02 (14,5) Chest EventScr (ITEM_BOOSTER_HP) idempotency, convoy overflow,
 *      Thief/Armory ITEM_CHESTKEY availability, and sGradoCh02MapChanges at (14,5). */
static void RunTestCh00CortegeRewardsAndCh02Chest(void)
{
    const EventScr * ch00EndScr = (const EventScr *)gGradoCh00Events.endingSceneEvents;
    int surv;

    /* 1a. Execute real EventScr_GradoCh00_Ending for 0, 1, 2, and 3 surviving Cortege NPCs. */
    for (surv = 0; surv <= 3; surv++)
    {
        struct Unit * amelia;
        struct Unit * u;
        u16 msgs[16];
        int killed = 0;
        int wantKill = 3 - surv;
        int k;

        ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
        memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
        sTestGiveItemCount = 0;
        sTestGiveItemOverflowCount = 0;
        GradoCh00_InitOpeningState();

        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        for (k = 0; k < UNIT_ITEM_COUNT; k++)
            amelia->items[k] = 0;

        for (u = gUnitArrayGreen; u < gUnitArrayGreen + 20 && killed < wantKill; u++)
        {
            if (u->pCharacterData != NULL && u->pCharacterData->number == GRADO_CHAR_CORTEGE)
            {
                u->state |= US_DEAD;
                killed++;
            }
        }
        EXPECT(killed == wantKill);
        GradoCh00_CheckCortegeStatus();

        int nMsgs = ExecuteTestEventScript(ch00EndScr, msgs, 16);
        int hasLostMsg = 0, hasIntactMsg = 0, hasPartialMsg = 0;
        for (k = 0; k < nMsgs; k++)
        {
            if (msgs[k] == GRADO_MSG_SCN_CH00_END_01_CORTEGE_LOST)
                hasLostMsg = 1;
            if (msgs[k] == GRADO_MSG_SCN_CH00_END_01_CORTEGE_INTACT)
                hasIntactMsg = 1;
            if (msgs[k] == GRADO_MSG_SCN_CH00_END_01_CORTEGE_PARTIAL)
                hasPartialMsg = 1;
        }

        if (surv == 0)
        {
            EXPECT(hasLostMsg == 1);
            EXPECT(hasIntactMsg == 0);
            EXPECT(hasPartialMsg == 0);
            EXPECT(sTestLastMsgBeforeGiveItem == 0);
            EXPECT(sTestGiveItemCount == 0);
            EXPECT(CountUnitItemId(amelia, ITEM_VULNERARY) == 0);
            EXPECT(CountUnitItemId(amelia, ITEM_ELIXIR) == 0);
            EXPECT(CountConvoyItemId(ITEM_VULNERARY) == 0);
            EXPECT(CountConvoyItemId(ITEM_ELIXIR) == 0);
        }
        else if (surv == 1 || surv == 2)
        {
            EXPECT(hasLostMsg == 0);
            EXPECT(hasIntactMsg == 0);
            EXPECT(hasPartialMsg == 1);
            EXPECT(sTestLastMsgBeforeGiveItem == GRADO_MSG_SCN_CH00_END_01_CORTEGE_PARTIAL);
            EXPECT(sTestGiveItemCount == 1);
            EXPECT(CountUnitItemId(amelia, ITEM_VULNERARY) == 1);
            EXPECT(CountUnitItemId(amelia, ITEM_ELIXIR) == 0);
            EXPECT(CountConvoyItemId(ITEM_VULNERARY) == 0);
            EXPECT(CountConvoyItemId(ITEM_ELIXIR) == 0);
        }
        else
        {
            EXPECT(hasLostMsg == 0);
            EXPECT(hasIntactMsg == 1);
            EXPECT(hasPartialMsg == 0);
            EXPECT(sTestLastMsgBeforeGiveItem == GRADO_MSG_SCN_CH00_END_01_CORTEGE_INTACT);
            EXPECT(sTestGiveItemCount == 1);
            EXPECT(CountUnitItemId(amelia, ITEM_ELIXIR) == 1);
            EXPECT(CountUnitItemId(amelia, ITEM_VULNERARY) == 0);
            EXPECT(CountConvoyItemId(ITEM_ELIXIR) == 0);
            EXPECT(CountConvoyItemId(ITEM_VULNERARY) == 0);
        }
    }

    /* 1b. Zero survivors also grants nothing and shows no thank-you dialogue even if CORTEGE_LOST was not pre-set. */
    {
        struct Unit * amelia;
        struct Unit * u;
        u16 msgs[16];
        int k, nMsgs;

        ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
        memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
        sTestGiveItemCount = 0;
        GradoCh00_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        for (k = 0; k < UNIT_ITEM_COUNT; k++)
            amelia->items[k] = 0;
        for (u = gUnitArrayGreen; u < gUnitArrayGreen + 20; u++)
        {
            if (u->pCharacterData != NULL && u->pCharacterData->number == GRADO_CHAR_CORTEGE)
                u->state |= US_DEAD;
        }
        nMsgs = ExecuteTestEventScript(ch00EndScr, msgs, 16);
        for (k = 0; k < nMsgs; k++)
        {
            EXPECT(msgs[k] != GRADO_MSG_SCN_CH00_END_01_CORTEGE_INTACT);
            EXPECT(msgs[k] != GRADO_MSG_SCN_CH00_END_01_CORTEGE_PARTIAL);
        }
        EXPECT(sTestLastMsgBeforeGiveItem == 0);
        EXPECT(sTestGiveItemCount == 0);
        EXPECT(CountUnitItemId(amelia, ITEM_VULNERARY) == 0);
        EXPECT(CountUnitItemId(amelia, ITEM_ELIXIR) == 0);
        EXPECT(CountConvoyItemId(ITEM_VULNERARY) == 0);
        EXPECT(CountConvoyItemId(ITEM_ELIXIR) == 0);
    }

    /* 1c. Convoy overflow + Duessel-retired control (3 Cortege survivors -> CORTEGE_INTACT before Elixir to convoy). */
    {
        struct Unit * amelia;
        u16 msgs[16];
        int k, nMsgs, hasDuesselAbsent = 0;

        ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
        memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
        sTestGiveItemCount = 0;
        sTestGiveItemOverflowCount = 0;
        GradoCh00_InitOpeningState();
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_PROLOGUE, 1);
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        for (k = 0; k < UNIT_ITEM_COUNT; k++)
            amelia->items[k] = ITEM_LANCE_IRON;

        nMsgs = ExecuteTestEventScript(ch00EndScr, msgs, 16);
        for (k = 0; k < nMsgs; k++)
            if (msgs[k] == GRADO_MSG_SCN_CH00_END_01_DUESSEL_ABSENT)
                hasDuesselAbsent = 1;
        EXPECT(hasDuesselAbsent == 1);
        EXPECT(sTestLastMsgBeforeGiveItem == GRADO_MSG_SCN_CH00_END_01_CORTEGE_INTACT);
        EXPECT(sTestGiveItemCount == 1);
        EXPECT(sTestGiveItemOverflowCount == 1);
        EXPECT(CountUnitItemId(amelia, ITEM_LANCE_IRON) == UNIT_ITEM_COUNT);
        EXPECT(CountUnitItemId(amelia, ITEM_ELIXIR) == 0);
        EXPECT(CountConvoyItemId(ITEM_ELIXIR) == 1);
    }

    /* 2. CH-02 (14,5) chest dispatched twice through real StartAvailableChestTileEvent(14, 5)
     *    -> native_flags.c -> grado_chest_dispatch.c -> CallTileChangeEvent(0) + CallEvent(EventScr_GradoCh02_OpenChest):
     *    verifies idempotency (exactly 1 ITEM_BOOSTER_HP + 1 map change), convoy overflow on full 5-slot
     *    inventory, pure-weapon Capital Armory stock, Thief ITEM_CHESTKEY drop availability, and sGradoCh02MapChanges at (14,5). */
    {
        const struct MapChange * mc = GetChapterMapChangesPointer(CHAPTER_L_2);
        const u16 * armory = GradoCh02_GetArmoryItems();
        struct Unit * amelia;
        struct Unit * thief;
        int armoryHasNonWeapon = 0;
        int i, k;

        EXPECT(mc != NULL);
        EXPECT(mc[0].id == 0 && mc[0].xOrigin == 14 && mc[0].yOrigin == 5
               && mc[0].xSize == 1 && mc[0].ySize == 1 && mc[0].data != NULL);
        for (i = 0; armory[i] != ITEM_NONE; i++)
        {
            if (armory[i] == ITEM_VULNERARY || armory[i] == ITEM_DOORKEY || armory[i] == ITEM_CHESTKEY)
                armoryHasNonWeapon = 1;
        }
        EXPECT(armoryHasNonWeapon == 0);

        /* 2a. Open inventory: dispatch StartAvailableChestTileEvent(14, 5) twice. */
        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
        sTestGiveItemCount = 0;
        sTestGiveItemOverflowCount = 0;
        sTestCallEventCount = 0;
        sTestLastCalledEvent = NULL;
        sTestTileChangeCount = 0;
        sTestLastTileChangeId = 0xFFFF;
        GradoCh02_InitOpeningState();
        thief = GetUnitFromCharId(GRADO_CHAR_CH02_INGRID_THIEF);
        EXPECT(thief != NULL && TestUnitHasItemId(thief, ITEM_CHESTKEY));

        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        for (k = 0; k < UNIT_ITEM_COUNT; k++)
            amelia->items[k] = 0;
        amelia->xPos = 14;
        amelia->yPos = 5;
        gActiveUnit = amelia;

        EXPECT(!CheckFlag(EVFLAG_TMP(21)));
        sTestAutoRunCalledEvents = 1;
        StartAvailableChestTileEvent(14, 5);
        sTestAutoRunCalledEvents = 0;
        EXPECT(CheckFlag(EVFLAG_TMP(21)));
        EXPECT(sTestCallEventCount == 1);
        EXPECT(sTestLastCalledEvent == (const u16 *)EventScr_GradoCh02_OpenChest);
        EXPECT(sTestLastMsgBeforeGiveItem == GRADO_MSG_SCN_CH02_CHEST);
        EXPECT(sTestTileChangeCount == 1 && sTestLastTileChangeId == 0);
        EXPECT(CountUnitItemId(amelia, ITEM_BOOSTER_HP) == 1);
        EXPECT(CountConvoyItemId(ITEM_BOOSTER_HP) == 0);

        /* Second StartAvailableChestTileEvent(14, 5) MUST NOT grant a second item or re-fire map change. */
        sTestAutoRunCalledEvents = 1;
        StartAvailableChestTileEvent(14, 5);
        sTestAutoRunCalledEvents = 0;
        EXPECT(sTestCallEventCount == 1);
        EXPECT(sTestTileChangeCount == 1);
        EXPECT(CountUnitItemId(amelia, ITEM_BOOSTER_HP) == 1);
        EXPECT(CountConvoyItemId(ITEM_BOOSTER_HP) == 0);

        /* 2b. Full 5-slot inventory: StartAvailableChestTileEvent(14, 5) twice delivers 1 Angelic Robe to convoy. */
        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
        sTestGiveItemCount = 0;
        sTestGiveItemOverflowCount = 0;
        sTestCallEventCount = 0;
        sTestLastCalledEvent = NULL;
        sTestTileChangeCount = 0;
        sTestLastTileChangeId = 0xFFFF;
        GradoCh02_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        for (k = 0; k < UNIT_ITEM_COUNT; k++)
            amelia->items[k] = ITEM_LANCE_IRON;
        amelia->xPos = 14;
        amelia->yPos = 5;
        gActiveUnit = amelia;

        sTestAutoRunCalledEvents = 1;
        StartAvailableChestTileEvent(14, 5);
        StartAvailableChestTileEvent(14, 5);
        sTestAutoRunCalledEvents = 0;
        EXPECT(CheckFlag(EVFLAG_TMP(21)));
        EXPECT(sTestCallEventCount == 1);
        EXPECT(sTestLastCalledEvent == (const u16 *)EventScr_GradoCh02_OpenChest);
        EXPECT(sTestLastMsgBeforeGiveItem == GRADO_MSG_SCN_CH02_CHEST);
        EXPECT(sTestTileChangeCount == 1 && sTestLastTileChangeId == 0);
        EXPECT(sTestGiveItemOverflowCount == 1);
        EXPECT(CountUnitItemId(amelia, ITEM_LANCE_IRON) == UNIT_ITEM_COUNT);
        EXPECT(CountUnitItemId(amelia, ITEM_BOOSTER_HP) == 0);
        EXPECT(CountConvoyItemId(ITEM_BOOSTER_HP) == 1);

        /* 2c. Red enemy Thief X7 opening chest (14,5): skips blue narration, grants Angelic Robe to X7 once. */
        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
        sTestGiveItemCount = 0;
        sTestGiveItemOverflowCount = 0;
        sTestCallEventCount = 0;
        sTestLastCalledEvent = NULL;
        sTestTileChangeCount = 0;
        sTestLastTileChangeId = 0xFFFF;
        GradoCh02_InitOpeningState();
        thief = GetUnitFromCharId(GRADO_CHAR_CH02_INGRID_THIEF);
        EXPECT(thief != NULL && thief->ai1 == AI_A_06 && thief->ai2 == AI_B_05);
        thief->items[1] = 0; /* Simulate Chest Key consumed on open */
        thief->xPos = 14;
        thief->yPos = 5;
        gActiveUnit = thief;
        gPlaySt.faction = FACTION_RED;

        sTestAutoRunCalledEvents = 1;
        StartAvailableChestTileEvent(14, 5);
        sTestAutoRunCalledEvents = 0;
        EXPECT(CheckFlag(EVFLAG_TMP(21)));
        EXPECT(sTestLastMsgBeforeGiveItem == 0);
        EXPECT(sTestTileChangeCount == 1 && sTestLastTileChangeId == 0);
        EXPECT(CountUnitItemId(thief, ITEM_BOOSTER_HP) == 1);
        EXPECT((thief->state & US_DROP_ITEM) != 0);
        EXPECT(TestUnitLastItem(thief) == ITEM_BOOSTER_HP);
    }

    /* 3. Regression (#669): CH-02 Civic Hall AREA(9,5,15,8), Turn 2 Roderich north withdrawal &
     *    Turn 2/4/5 Armory camera/cursor/open-notice bytecode verification. */
    {
        const EventListScr * miscList = (const EventListScr *)gGradoCh02Events.miscBasedEvents;
        const EventListScr * turnList = (const EventListScr *)gGradoCh02Events.turnBasedEvents;
        const EventScr * civicScr = NULL;
        const EventScr * turn2Scr = (const EventScr *)(uintptr_t)turnList[1];
        const EventScr * turn4Scr = (const EventScr *)(uintptr_t)turnList[7];
        const EventScr * turn5Scr = (const EventScr *)(uintptr_t)turnList[10];
        u16 msgs[16];
        int n, foundArea = 0;
        int goldBefore;
        struct Unit * thief;
        struct Unit * ingrid;
        struct Unit * amelia;

        while ((miscList[0] & 0xFFFFu) != EVT_LIST_CMD_END)
        {
            u16 cmd = (u16)(miscList[0] & 0xFFFFu);
            if (cmd == EVT_LIST_CMD_AREA)
            {
                u32 rect = (u32)miscList[2];
                if ((rect & 0xFFu) == 9u && ((rect >> 8) & 0xFFu) == 5u
                    && ((rect >> 16) & 0xFFu) == 15u && ((rect >> 24) & 0xFFu) == 8u)
                {
                    foundArea = 1;
                    civicScr = (const EventScr *)(uintptr_t)miscList[1];
                    EXPECT(((miscList[0] >> 16) & 0xFFFFu) == EVFLAG_TMP(20));
                    break;
                }
            }
            miscList += 3;
        }
        EXPECT(foundArea == 1 && civicScr != NULL);

        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        GradoCh02_InitOpeningState();
        goldBefore = gPlaySt.partyGoldAmount;

        /* Negative control 1: Red Thief X7 waiting inside (9,5)-(15,8) re-arms EVFLAG_TMP(20), 0 dialogue, 0G. */
        thief = GetUnitFromCharId(GRADO_CHAR_CH02_INGRID_THIEF);
        EXPECT(thief != NULL);
        gPlaySt.faction = FACTION_RED;
        gActiveUnit = thief;
        SetFlag(EVFLAG_TMP(20)); /* Simulate StartEventFromInfo pre-setting AREA flag */
        n = ExecuteTestEventScript(civicScr, msgs, 16);
        EXPECT(n == 0);
        EXPECT(!CheckFlag(EVFLAG_TMP(20)));
        EXPECT(gPlaySt.partyGoldAmount == goldBefore);

        /* Negative control 2: Green NPC waiting inside (9,5)-(15,8) also re-arms EVFLAG_TMP(20), 0 dialogue, 0G. */
        ingrid = GetUnitFromCharId(GRADO_CHAR_INGRID);
        EXPECT(ingrid != NULL);
        gPlaySt.faction = FACTION_GREEN;
        gActiveUnit = ingrid;
        SetFlag(EVFLAG_TMP(20));
        n = ExecuteTestEventScript(civicScr, msgs, 16);
        EXPECT(n == 0);
        EXPECT(!CheckFlag(EVFLAG_TMP(20)));
        EXPECT(gPlaySt.partyGoldAmount == goldBefore);

        /* Positive: First blue unit inside (9,5)-(15,8) plays SCN-CH02-VISIT-CIVIC, grants +500G, keeps flag set. */
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        gPlaySt.faction = FACTION_BLUE;
        gActiveUnit = amelia;
        SetFlag(EVFLAG_TMP(20));
        n = ExecuteTestEventScript(civicScr, msgs, 16);
        EXPECT(n == 1 && msgs[0] == GRADO_MSG_SCN_CH02_VISIT_CIVIC);
        EXPECT(CheckFlag(EVFLAG_TMP(20)));
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);

        /* Idempotency: Re-entering Civic Hall (even if chapter flag cleared on reload) grants 0 dialogue & 0G. */
        ClearFlag(EVFLAG_TMP(20));
        n = ExecuteTestEventScript(civicScr, msgs, 16);
        EXPECT(n == 0);
        EXPECT(CheckFlag(EVFLAG_TMP(20)));
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 500);

        /* Turn 2 CENTRAL: Roderich camera/cursor + Armory camera/cursor/open notice + 3 MOVEs & 3 DISAs north. */
        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        GradoCh02_InitOpeningState();
        sTestAutoMenuChoice = GRADO_LEGITIMACY_CENTRAL;
        n = ExecuteTestEventScript(turn2Scr, msgs, 16);
        sTestAutoMenuChoice = GRADO_LEGITIMACY_UNSET;
        EXPECT(sTestLastCamCount >= 4);
        EXPECT(sTestLastCumoCount >= 3);
        EXPECT(sTestLastMoveCount == 3);
        /* Verify exact decoded northward withdrawal MOVE units & northern staircase destinations! */
        EXPECT(sTestLastMoves[0].selector == (u16)CHAR_EVT_POSITION_AT_SLOTB
               && sTestLastMoves[0].resolvedCharId == GRADO_CHAR_CH02_RODERICH_GUARD
               && sTestLastMoves[0].srcX == 12 && sTestLastMoves[0].srcY == 2
               && sTestLastMoves[0].dstX == 8 && sTestLastMoves[0].dstY == 0);
        EXPECT(sTestLastMoves[1].selector == GRADO_CHAR_RODERICH
               && sTestLastMoves[1].resolvedCharId == GRADO_CHAR_RODERICH
               && sTestLastMoves[1].srcX == 13 && sTestLastMoves[1].srcY == 2
               && sTestLastMoves[1].dstX == 9 && sTestLastMoves[1].dstY == 0);
        EXPECT(sTestLastMoves[2].selector == (u16)CHAR_EVT_POSITION_AT_SLOTB
               && sTestLastMoves[2].resolvedCharId == GRADO_CHAR_CH02_RODERICH_GUARD
               && sTestLastMoves[2].srcX == 14 && sTestLastMoves[2].srcY == 2
               && sTestLastMoves[2].dstX == 10 && sTestLastMoves[2].dstY == 0);
        EXPECT(sTestLastDisaCount == 3);
        EXPECT(sTestLastDisaChars[0] == GRADO_CHAR_RODERICH
               && sTestLastDisaChars[1] == GRADO_CHAR_CH02_RODERICH_GUARD
               && sTestLastDisaChars[2] == GRADO_CHAR_CH02_RODERICH_GUARD);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) == NULL);
        EXPECT(CountFactionUnits(FACTION_RED, GRADO_CHAR_CH02_RODERICH_GUARD) == 0);
        EXPECT(msgs[n - 2] == GRADO_MSG_UI_NOTICE_CH02_ARMORY_OPEN);

        /* Turn 4 COUNCIL Armory unlock: camera/cursor on (1,10) + shopkeeper + open notice. */
        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        GradoCh02_InitOpeningState();
        GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_COUNCIL);
        n = ExecuteTestEventScript(turn4Scr, msgs, 16);
        EXPECT(n == 2 && msgs[0] == GRADO_MSG_SCN_CH02_SHOP_OPEN_PART1 && msgs[1] == GRADO_MSG_UI_NOTICE_CH02_ARMORY_OPEN);
        EXPECT(sTestLastCamCount == 1 && sTestLastCumoCount == 1);

        /* Turn 5 LOCAL Armory unlock: camera/cursor on (1,10) + shopkeeper + open notice. */
        ResetTestWorld(CHAPTER_L_2, GRADO_DIFF_NORMAL);
        GradoCh02_InitOpeningState();
        GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_LOCAL);
        n = ExecuteTestEventScript(turn5Scr, msgs, 16);
        EXPECT(n == 2 && msgs[0] == GRADO_MSG_SCN_CH02_SHOP_OPEN_LOCAL && msgs[1] == GRADO_MSG_UI_NOTICE_CH02_ARMORY_OPEN);
        EXPECT(sTestLastCamCount == 1 && sTestLastCumoCount == 1);

        /* Sibling regressions (#669): CH-00 OmenAltar AREA blue-only guard & CH-09/CH-15 disabled Vendor help boxes. */
        {
            const EventListScr * ch00Misc = (const EventListScr *)gGradoCh00Events.miscBasedEvents;
            const EventScr * altarScr = NULL;
            struct MenuItemProc fakeItem;
            struct Unit * enemy;

            while ((ch00Misc[0] & 0xFFFFu) != EVT_LIST_CMD_END)
            {
                if ((ch00Misc[0] & 0xFFFFu) == EVT_LIST_CMD_AREA)
                {
                    altarScr = (const EventScr *)(uintptr_t)ch00Misc[1];
                    break;
                }
                ch00Misc += 3;
            }
            EXPECT(altarScr != NULL);

            ResetTestWorld(CHAPTER_L_PROLOGUE, GRADO_DIFF_NORMAL);
            GradoCh00_InitOpeningState();
            enemy = GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER);
            EXPECT(enemy != NULL);
            gPlaySt.faction = FACTION_RED;
            gActiveUnit = enemy;
            SetFlag(EVFLAG_TMP(13));
            n = ExecuteTestEventScript(altarScr, msgs, 16);
            EXPECT(n == 0 && !CheckFlag(EVFLAG_TMP(13)));

            amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            gPlaySt.faction = FACTION_BLUE;
            gActiveUnit = amelia;
            SetFlag(EVFLAG_TMP(13));
            n = ExecuteTestEventScript(altarScr, msgs, 16);
            EXPECT(n == 1 && msgs[0] == GRADO_MSG_SCN_CH00_OMEN_FLAG && CheckFlag(EVFLAG_TMP(13)));

            /* CH-09 pre-Visit Vendor (19,3) -> MENU_DISABLED + GRADO_MSG_UI_DESC_CH09_VENDOR_CLOSED */
            gBmMapSize.x = 22;
            gBmMapSize.y = 16;
            ResetTestWorld(GRADO_CHAPTER_CH09, GRADO_DIFF_NORMAL);
            GradoCh09_InitOpeningState();
            amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            amelia->xPos = 19;
            amelia->yPos = 3;
            amelia->state &= ~US_HAS_MOVED;
            gActiveUnit = amelia;
            EXPECT(VendorCommandUsability(NULL, 0) == MENU_DISABLED);
            memset(&fakeItem, 0, sizeof(fakeItem));
            fakeItem.availability = MENU_DISABLED;
            sTestFrozenHelpBoxCount = 0;
            sTestLastFrozenHelpMsgId = 0;
            EXPECT(VendorCommandEffect(NULL, &fakeItem) == MENU_ACT_SND6B);
            EXPECT(sTestFrozenHelpBoxCount == 1 && sTestLastFrozenHelpMsgId == GRADO_MSG_UI_DESC_CH09_VENDOR_CLOSED);

            /* CH-15 MED=REFUSE Vendor (4,2) -> MENU_DISABLED + GRADO_MSG_UI_DESC_CH15_VENDOR_CLOSED */
            gBmMapSize.x = 24;
            gBmMapSize.y = 16;
            ResetTestWorld(GRADO_CHAPTER_CH15, GRADO_DIFF_NORMAL);
            GradoCh15_InitOpeningState();
            GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_REFUSE);
            amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            amelia->xPos = 4;
            amelia->yPos = 2;
            amelia->state &= ~US_HAS_MOVED;
            gActiveUnit = amelia;
            EXPECT(VendorCommandUsability(NULL, 0) == MENU_DISABLED);
            sTestFrozenHelpBoxCount = 0;
            sTestLastFrozenHelpMsgId = 0;
            EXPECT(VendorCommandEffect(NULL, &fakeItem) == MENU_ACT_SND6B);
            EXPECT(sTestFrozenHelpBoxCount == 1 && sTestLastFrozenHelpMsgId == GRADO_MSG_UI_DESC_CH15_VENDOR_CLOSED);
            gBmMapSize.x = 16;
            gBmMapSize.y = 12;
        }
    }
}

int main(void)
{
    static const enum GradoTestDifficulty kDiffs[3] = {
        GRADO_DIFF_EASY, GRADO_DIFF_NORMAL, GRADO_DIFF_HARD
    };
    int d;

    RunTestCh00MainAndDifficulty();
    RunTestCh00RetreatAndLeadership();
    for (d = 0; d < 3; d++)
    {
        RunTestCh02ChoiceBranch(GRADO_LEGITIMACY_CENTRAL, 5, 2, kDiffs[d]);
        RunTestCh02ChoiceBranch(GRADO_LEGITIMACY_COUNCIL, 3, 4, kDiffs[d]);
        RunTestCh02ChoiceBranch(GRADO_LEGITIMACY_LOCAL,   3, 5, kDiffs[d]);
    }
    RunTestCh02RetreatAndSoftlockSafety();
    RunTestRound5Regressions();
    RunTestRound6Regressions();
    RunTestRound7Regressions();
    RunTestRound8Regressions();
    RunTestRound9Regressions();
    RunTestRound10RetiredDuesselDrusDefeat();
    RunTestCh00CortegeRewardsAndCh02Chest();

    printf("{\"status\":\"ok\",\"contracts\":[\"TEST-CH00-MAIN\",\"TEST-CH00-RETREAT\",\"TEST-CH00-STATE\",\"TEST-CH02-MAIN\",\"TEST-CH02-RETREAT\",\"TEST-CH02-STATE\"],\"choice_branches\":3,\"difficulties\":3,\"ch00_cortege_reward_tiers_verified\":true,\"ch02_chest_reward_verified\":true}\n");
    return 0;
}
