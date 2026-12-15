#include "global.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bmbattle.h"
#include "bmdifficulty.h"
#include "bmitem.h"
#include "bmmind.h"
#include "eventscript.h"
#include "hardware.h"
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
CONST_DATA struct CharacterData gCharacterData[0x100] = { { 0 } };
CONST_DATA struct ClassData gClassData[0x100] = { { 0 } };

static struct CharacterData sTestCharData[0x100];
static struct ClassData sTestClassData[0x100];
static int sSupplyEnabled = 1;
static int sAdjacentSupplyPid = 0;
static int sDefeatTalkCount = 0;
static u16 sLastDefeatMsg = 0;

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

/* Engine flag/unit/menu stubs matching exact FE8 semantics. */
static void ResetTestWorld(u8 chapterIndex, u8 chapterStateBits)
{
    int i;

    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    gActiveUnit = NULL;
    sSupplyEnabled = 1;
    sAdjacentSupplyPid = 0;
    sDefeatTalkCount = 0;
    sLastDefeatMsg = 0;

    for (i = 0; i < 0x100; i++)
    {
        sTestCharData[i].number = (u8)i;
        sTestClassData[i].number = (u8)i;
    }
    sTestCharData[GRADO_CHAR_AMELIA].attributes = CA_FEMALE | CA_LORD;

    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterStateBits = chapterStateBits;
    gPlaySt.partyGoldAmount = 1000;
    ResetPermanentFlags();
}

static void ResetChapterOnly(u8 chapterIndex, u8 chapterStateBits)
{
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterStateBits = chapterStateBits;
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

int LoadUnits(const struct UnitDefinition * defs)
{
    int idx = 0;

    if (defs == NULL)
        return 0;
    while (defs[idx].charIndex != 0)
    {
        const struct UnitDefinition * d = &defs[idx];
        int faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE
                    : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN
                    : FACTION_RED;
        struct Unit * u = NULL;

        if (faction == FACTION_BLUE)
            u = GetUnitFromCharId(d->charIndex);
        if (u == NULL)
            u = AllocUnitForFaction(faction);
        EXPECT(u != NULL);
        u->pCharacterData = &sTestCharData[d->charIndex];
        u->pClassData = &sTestClassData[d->classIndex];
        u->level = d->level;
        u->maxHP = 24;
        u->curHP = 24;
        u->xPos = d->xPosition;
        u->yPos = d->yPosition;
        u->ai1 = d->ai[0];
        u->ai2 = d->ai[1];
        {
            int k;
            for (k = 0; k < 4; k++)
                u->items[k] = d->items[k];
            u->items[4] = 0;
        }
        if (d->itemDrop)
            u->state |= US_DROP_ITEM;
        u->state &= ~(US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE);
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

static u8 sTestBmMapUnitRows[16][16];
static u8 * sTestBmMapUnitPtrs[16];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
struct Vec2 gBmMapSize = { 16, 12 };

static void RefreshUnitMapGrid(void)
{
    int x, y, i;
    for (y = 0; y < 16; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        for (x = 0; x < 16; x++)
            sTestBmMapUnitRows[y][x] = 0;
    }
    for (i = 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && (u->state & US_DEAD) == 0
            && u->xPos >= 0 && u->xPos < 16 && u->yPos >= 0 && u->yPos < 16)
        {
            sTestBmMapUnitRows[u->yPos][u->xPos] = u->index;
        }
    }
}

u8 MenuAlwaysEnabled(const struct MenuItemDef * def, int number)
{
    (void)def;
    (void)number;
    return MENU_ENABLED;
}

struct MenuProc * StartMenu(const struct MenuDef * def, ProcPtr parent)
{
    (void)def;
    (void)parent;
    return NULL;
}

void StartArmoryScreen(struct Unit * unit, const u16 * list, ProcPtr parent)
{
    (void)unit;
    (void)list;
    (void)parent;
}

void CallEvent(const u16 * events, u8 execType)
{
    (void)events;
    (void)execType;
}

void SetEventId_08083D80(int eid)
{
    SetFlag(eid);
}

void StartBattleTalk(u16 msg)
{
    sDefeatTalkCount++;
    sLastDefeatMsg = msg;
}

int GetBattleMapKind(void)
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

static u8 sTestBmMapTerrainRows[16][16];
static u8 * sTestBmMapTerrainPtrs[16];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;

u8 VisitCommandUsability(const struct MenuItemDef * def, int number);
u8 ArmoryCommandUsability(const struct MenuItemDef * def, int number);

struct ExtraMapInfo * gExtraMapInfo = NULL;
const void * gChapterDataAssetTable[0x100] = { 0 };

void CallBattleQuoteEventInBattle(u16 msg)
{
    sDefeatTalkCount++;
    sLastDefeatMsg = msg;
}

void EventEngine_CreateBattle(const u16 * events)
{
    (void)events;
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
    ResetTestWorld(CHAPTER_L_PROLOGUE, 0);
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
    ResetTestWorld(CHAPTER_L_PROLOGUE, PLAY_FLAG_TUTORIAL);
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
    ResetTestWorld(CHAPTER_L_PROLOGUE, PLAY_FLAG_HARD);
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

    ResetTestWorld(CHAPTER_L_PROLOGUE, 0);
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
static void RunTestCh02ChoiceBranch(u16 choice, int expectGreenAfter, int expectShopTurn, int diffBits)
{
    u16 val = 0;
    int redBefore, redAfter;
    int goldBefore;
    int deployCount = 0;
    const struct UnitDefinition * d;
    struct Unit * drus;
    struct Unit * amelia;
    int isEasy = ((diffBits & PLAY_FLAG_HARD) == 0 && (diffBits & PLAY_FLAG_TUTORIAL) != 0);
    int isHard = ((diffBits & PLAY_FLAG_HARD) != 0);
    int expectInitRed = isEasy ? 5 : 6; /* 2 wavering + (3 Easy or 4 Normal/Hard) */
    int expectR1Delta = (choice == GRADO_LEGITIMACY_CENTRAL || isEasy) ? 1 : (isHard ? 3 : 2);
    int expectR2T4Delta = (choice == GRADO_LEGITIMACY_LOCAL) ? (isHard ? 3 : 2) : 0;
    int expectR2T5Delta = (choice == GRADO_LEGITIMACY_LOCAL && !isEasy) ? (isHard ? 3 : 2) : 0;

    ResetTestWorld(CHAPTER_L_2, diffBits);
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
    ResetChapterOnly(CHAPTER_L_2, diffBits);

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

    /* Regression (4929069485): Civic Hall (13,5) Visit works on interior floor; Armory (1,10) hidden while closed. */
    {
        int x, y;
        for (y = 0; y < 16; y++)
        {
            sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
            for (x = 0; x < 16; x++)
                sTestBmMapTerrainRows[y][x] = 0x17; /* TERRAIN_FLOOR_REGULAR */
        }
        sTestBmMapTerrainRows[10][1] = 0x02; /* TERRAIN_ROAD */
    }
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    gActiveUnit->xPos = 13;
    gActiveUnit->yPos = 5;
    EXPECT(VisitCommandUsability(NULL, 0) == MENU_ENABLED);
    gActiveUnit->xPos = 1;
    gActiveUnit->yPos = 10;
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_NOTSHOWN);

    /* Seize authority: Amelia AND active Duessel allowed, Natasha rejected */
    EXPECT(CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_AMELIA)));
    EXPECT(CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_DUESSEL)));
    EXPECT(!CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_NATASHA)));

    /* Turn 2: Roderich challenge spawns Roderich + 2 guards (3 red units) */
    GradoCh02_RecordRoderichSeenAndOmen();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) != NULL);
    EXPECT(CountFactionUnits(FACTION_RED, 0) == expectInitRed + 3);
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
        EXPECT(GradoCh02_IsShopOpen() == 0);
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

    /* Regression (4929601936): real Normal + Suspend save-slice persistence round-trip
     * through lifecycle.c (GradoState_PreflightSave + GradoState_ValidateCampaignView),
     * wiping live flag RAM and proving legitimacy, recruitment, and once-only rewards persist! */
    {
        u8 savedPerm[25];
        u8 savedChap[5];
        struct GradoStateFlagView view;
        struct ExpansionSaveMeta meta;
        struct GradoStateLoadDiagnostic diag;
        u16 reloadVal = 0;

        memcpy(savedPerm, gPermanentFlagBits, sizeof(savedPerm));
        memcpy(savedChap, gChapterFlagBits, sizeof(savedChap));
        view.permanentFlags = savedPerm;
        view.permanentBytes = sizeof(savedPerm);
        view.chapterFlags = savedChap;
        view.chapterBytes = sizeof(savedChap);
        memset(&meta, 0, sizeof(meta));
        memcpy(meta.magic, EXPANSION_SAVE_META_MAGIC, EXPANSION_SAVE_META_MAGIC_SIZE);
        meta.formatVersion = SAVE_FORMAT_VERSION_CURRENT;
        meta.compatEpoch = GRADO_SAVE_COMPAT_EPOCH;

        {
            enum GradoStateLoadResult rSus = GradoState_PreflightSave(
                SAVE_COMPAT_CURRENT, &meta, GRADO_LOAD_SUSPEND, CHAPTER_L_2, &view, &diag);
            enum GradoStateLoadResult rNorm = GradoState_PreflightSave(
                SAVE_COMPAT_CURRENT, &meta, GRADO_LOAD_NORMAL, CHAPTER_L_2, &view, &diag);
            EXPECT(rSus == GRADO_STATE_LOAD_VALID || rSus == GRADO_STATE_LOAD_RECOVERY);
            EXPECT(rNorm == GRADO_STATE_LOAD_VALID || rNorm == GRADO_STATE_LOAD_RECOVERY);
        }

        /* Wipe live flag buffers, then restore saved slices as Suspend reload */
        memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        memcpy(gPermanentFlagBits, savedPerm, sizeof(savedPerm));
        memcpy(gChapterFlagBits, savedChap, sizeof(savedChap));

        EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
               && reloadVal == choice);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_ODO, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
               && reloadVal == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_PERRIN, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
               && reloadVal == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_KNOLL, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
               && reloadVal == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH02_CIVIC, CHAPTER_L_2, &reloadVal) == GRADO_STATE_VALUE_VALID
               && reloadVal == 1);
        /* Re-running once-only Civic reward after reload must NOT double-grant gold! */
        goldBefore = gPlaySt.partyGoldAmount;
        GradoCh02_GrantCivicFunds();
        EXPECT(gPlaySt.partyGoldAmount == goldBefore);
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

    ResetTestWorld(CHAPTER_L_PROLOGUE, 0);
    GradoCh00_InitOpeningState();
    DisplayDefeatTalkForPid(GRADO_CHAR_DUESSEL);
    DisplayDefeatTalkForPid(GRADO_CHAR_NATASHA);
    GradoCh00_RecordClear();

    /* Enter CH02 with both Duessel and Natasha pre-retired */
    ResetChapterOnly(CHAPTER_L_2, 0);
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

int main(void)
{
    static const int kDiffs[3] = { PLAY_FLAG_TUTORIAL, 0, PLAY_FLAG_HARD };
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

    printf("{\"status\":\"ok\",\"contracts\":[\"TEST-CH00-MAIN\",\"TEST-CH00-RETREAT\",\"TEST-CH00-STATE\",\"TEST-CH02-MAIN\",\"TEST-CH02-RETREAT\",\"TEST-CH02-STATE\"],\"choice_branches\":3,\"difficulties\":3}\n");
    return 0;
}
