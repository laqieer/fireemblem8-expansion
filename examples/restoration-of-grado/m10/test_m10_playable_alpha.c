#include "global.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "agb_sram.h"
#include "bm.h"
#include "bmbattle.h"
#include "bmdifficulty.h"
#include "bmitem.h"
#include "bmmenu.h"
#include "bmmind.h"
#include "bmreliance.h"
#include "bmsave.h"
#include "bmtrick.h"
#include "bmudisp.h"
#include "bmunit.h"
#include "chap_title.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "ctc.h"
#include "ending_details.h"
#include "event.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "expansion_config.h"
#include "fontgrp.h"
#include "hardware.h"
#include "proc.h"
#include "scene.h"
#include "uimenu.h"
#include "unit_icon_data.h"
#include "worldmap.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "constants/songs.h"
#include "constants/terrains.h"
#include "constants/worldmap.h"
#include "EAstdlib.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_ending_rules.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"
#include "m10_armory_shop_plan.h"

/* Real generated Grado support & character tables (26 playable owners, 44 pairs). */
#include "grado_m10_generated_tables.inc"
/* Real TileConfiguration1 terrain table + decoded .mar open-village base tiles. */
#include "grado_m10_tileconfig1.inc"

/* Production symbols from linked Grado providers and FE8 core sources */
extern struct CharacterEndingEnt CONST_DATA gCharacterEndings_Eirika[];
extern struct CharacterEndingEnt CONST_DATA gCharacterEndings_Ephraim[];
extern struct CharacterEndingEnt * CONST_DATA gCharacterEndingsByRoute[];
extern struct EndingTitleEnt CONST_DATA gCharacterEndingTitleLut[];
extern struct EndingDefeatEnt CONST_DATA gCharacterEndingDefeatLut[];
extern struct SupportTalkEnt CONST_DATA gSupportTalkList[];
extern struct Text * CONST_DATA gpCharacterEndingTexts;
extern int GetPidTitleTextId(int pid);
extern int GetPidDefeatType(int pid);
extern char * GetPidDefeatedEndingString(int pid);
extern void EndingBattleInitText(struct EndingBattleTextProc * proc);
extern bool DoesUnitHavePairedEnding(struct CharacterEndingEnt * pairingEnt, struct Unit * unit);
extern void LoadNextCharacterEnding(struct CharacterEndingProc * proc);
extern int GradoChapterTitle_RenderToBuffer(u32 * dst64Tiles, u32 titleId);
extern int GetChapterTitleWM(struct PlaySt * chapterData);
extern u32 GetBattleMapKind(void);
extern s8 CanUnitSeize(struct Unit * unit);
extern bool IsCharacterForceDeployed_(u16 pid);
extern s8 CheckBattleDefeatTalk(u8 pid);
extern void DisplayDefeatTalkForPid(u8 pid);
extern void StartAvailableChestTileEvent(s8 x, s8 y);

/* Real Huffman-encoded English message table from generated msg_data.c */
extern const u8 * const gMsgTable[];
extern const u32 gMsgHuffmanTable[];
extern const u32 * const gMsgHuffmanTableRoot;

/* Real generated class & item tables */
extern CONST_DATA struct ClassData gClassData[];
extern CONST_DATA struct ItemData gItemData[];

/* Global engine RAM surfaces */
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
struct LCDControlBuffer gLCDControlBuffer;
u8 gGenericBuffer[0x2000];
u16 gBG0TilemapBuffer[32 * 32];
u16 gBG1TilemapBuffer[32 * 32];
u16 gBG2TilemapBuffer[32 * 32];
struct GMapData gGMData;
struct Struct030017A0 gDungeonState;
struct ExtraMapInfo * gExtraMapInfo = NULL;
const void * gChapterDataAssetTable[0x100] = { 0 };
struct Font * gActiveFont = NULL;
struct Font gDefaultFont;
ChapTitle chap_title_data[0x50];
u16 gPaletteBuffer[0x200];
s8 sModifiedPalette;
struct ActiveEventRegistry gActiveEventRegistry;
struct KeyStatusBuffer sKeyStatusBuffer;
struct KeyStatusBuffer * gKeyStatusPtr = &sKeyStatusBuffer;
u16 gUnknown_0202BCB0[0x100];

/* Real monster spawn locations matching src/worldmap_timemons.c so reverting
 * providers/chapter_title.c's GetChapterTitleWM bound breaks CH-16/CH-17! */
const u8 gWMMonsterSpawnLocations[WM_MON_LOC_MAX] = {
    [WM_MON_LOC_0] = WM_NODE_ZahaWoods,
    [WM_MON_LOC_1] = WM_NODE_AdlasPlains,
    [WM_MON_LOC_2] = WM_NODE_TerazPlateau,
    [WM_MON_LOC_3] = WM_NODE_HamillCanyon,
    [WM_MON_LOC_4] = WM_NODE_Bethroen,
    [WM_MON_LOC_5] = WM_NODE_ZaalbulMarsh,
    [WM_MON_LOC_6] = WM_NODE_NarubeRiver,
    [WM_MON_LOC_7] = WM_NODE_NelerasPeak,
    [WM_MON_LOC_8] = WM_NODE_MelkaenCoast,
};
const u8 gWMMonsterSpawnsSize = WM_MON_LOC_MAX;
const struct GMapNodeData gWMNodeData[0x40] = { { 0 } };

static u8 sTestBmMapUnitRows[32][32];
static u8 * sTestBmMapUnitPtrs[32];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[32][32];
static u8 * sTestBmMapTerrainPtrs[32];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
static u8 sTestBmMapFogRows[32][32];
static u8 * sTestBmMapFogPtrs[32];
u8 ** gBmMapFog = sTestBmMapFogPtrs;
static u16 sTestBmMapBaseTileRows[32][32];
static u16 * sTestBmMapBaseTilePtrs[32];
u16 ** gBmMapBaseTiles = sTestBmMapBaseTilePtrs;
struct Vec2 gBmMapSize = { 26, 20 };
u16 CONST_DATA gObject_8x8[] = { 1, 0, 0, 0 };
static int sMarkedTileOamPushCount = 0;
static int sMarkedTileOamLastX = -1;
static int sMarkedTileOamLastY = -1;
static int sMarkedTileOamLastTileBase = -1;

void CallARM_PushToSecondaryOAM(int x, int y, const u16 * oamData, int tileBase)
{
    (void)oamData;
    sMarkedTileOamPushCount++;
    sMarkedTileOamLastX = x;
    sMarkedTileOamLastY = y;
    sMarkedTileOamLastTileBase = tileBase;
}

static u8 sTestSram[CART_SRAM_SIZE];
static const struct ClassData sEmptyClass = { 0 };
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sTestGameClock = 20260;
static u32 sTestEventSlotCounter = 0u;
static char sHostMsgBuf[2048];
static int sLastProcGotoLabel = -1;
static int sTileChangeCallCount = 0;
static int sLastTileChangeId = -1;
static int sAutoExecCalledEvent = 0;
static int sGameOverEventCalled = 0;
static int sMnc2Fired = 0;
static int sLastMnc2Chapter = -1;
static int sMnc4Reached = 0;
static int sProductionTriggerClears = 0;
static int sTriggerNegControlsPassed = 0;
static int sPathAVillagesClosedViaEvent = 0;
static int sVillageClosureNegControlsPassed = 0;
static int sBwlSramRoundtripVerified = 0;
static int sBwlSramZeroNegControl = 0;
static int sDefeatTalkNonLordNegControl = 0;
static int sCompiledGoldRewardPathsVerified = 0;
static int sTransitiveDoublePayNegControlPassed = 0;
static int sMidMapEnemyFocusEventsVerified = 0;
static int sChapterDestPosMarkersVerified = 0;
static int sChapterDestPosNegControlPassed = 0;
static int sDefeatTalkPlayableMatrixVerified = 0;
static int sDefeatTalkNamedOfficersVerified = 0;
static int sDefeatTalkNegControlPassed = 0;
static u32 sEvBits = 0u;
static int sForcedTileCmd = 0;

static int sMenuQueue[32];
static int sMenuQueueLen = 0;
static int sMenuQueuePos = 0;

static void FailTest(const char * msg, int line)
{
    fprintf(stderr, "M10 FAIL (line %d): %s\n", line, msg);
    exit(1);
}

#define EXPECT(cond) \
    do { \
        if (!(cond)) \
            FailTest(#cond, __LINE__); \
    } while (0)

static void QueueMenus(const int * actions, int n)
{
    int i;
    EXPECT(n >= 0 && n <= 32);
    sMenuQueueLen = n;
    sMenuQueuePos = 0;
    for (i = 0; i < n; i++)
        sMenuQueue[i] = actions[i];
}

/* Exact vanilla worldmap node->chapter mapping for CH-00..CH-FINAL so
 * GradoNative_GetChapterTitleWM genuinely maps CH-16->NarubeRiver & CH-17->NelerasPeak! */
int WMLoc_GetChapterId(int nodeId)
{
    switch (nodeId)
    {
        case WM_NODE_ZahaWoods:    return CHAPTER_L_4;
        case WM_NODE_AdlasPlains:  return CHAPTER_L_6;
        case WM_NODE_TerazPlateau: return CHAPTER_E_10;
        case WM_NODE_HamillCanyon: return CHAPTER_E_13;
        case WM_NODE_Bethroen:     return CHAPTER_E_12;
        case WM_NODE_NarubeRiver:  return CHAPTER_E_17; /* GRADO_CHAPTER_CH16 (17) */
        case WM_NODE_NelerasPeak:  return CHAPTER_E_18; /* GRADO_CHAPTER_CH17 (18) */
        default:                   return -1;
    }
}

/* Real FE8 Huffman decoder against generated msg_data.c */
static void DecodeMsgDataHuffmanInto(int index, char * outBuf, size_t outCap)
{
    const u8 * input;
    const u32 * current;
    u32 rootIndex;
    u32 nodeCount;
    u32 inputByteIndex = 0;
    u32 bitIndex = 8;
    u8 inputByte = 0;
    size_t outLen = 0;

    EXPECT(index >= 0);
    EXPECT(gMsgHuffmanTableRoot >= gMsgHuffmanTable);
    input = gMsgTable[index];
    EXPECT(input != NULL);

    rootIndex = (u32)(gMsgHuffmanTableRoot - gMsgHuffmanTable);
    nodeCount = rootIndex + 1u;

    for (;;)
    {
        u32 node;
        u32 steps = 0;
        u32 symbol;
        u8 low, high;

        current = gMsgHuffmanTableRoot;
        for (;;)
        {
            u32 bit, childIndex;
            EXPECT(steps++ < nodeCount);
            node = *current;
            EXPECT((node & 0x80000000u) == 0u);
            if (bitIndex == 8u)
            {
                inputByte = input[inputByteIndex++];
                bitIndex = 0u;
            }
            bit = (inputByte >> bitIndex) & 1u;
            bitIndex++;
            childIndex = bit ? ((node >> 16) & 0xFFFFu) : (node & 0xFFFFu);
            EXPECT(childIndex < nodeCount);
            current = &gMsgHuffmanTable[childIndex];
            node = *current;
            if ((node & 0x80000000u) != 0u)
                break;
        }

        symbol = node & 0xFFFFu;
        low = (u8)(symbol & 0xFFu);
        high = (u8)((symbol >> 8) & 0xFFu);

        EXPECT(outLen + 1 < outCap);
        outBuf[outLen++] = (char)low;
        if (low == 0)
            return;
        if (high != 0)
        {
            EXPECT(outLen + 1 < outCap);
            outBuf[outLen++] = (char)high;
        }
    }
}

char * GetStringFromIndex(int index)
{
    DecodeMsgDataHuffmanInto(index, sHostMsgBuf, sizeof(sHostMsgBuf));
    return sHostMsgBuf;
}

const struct CharacterData * GetCharacterData(int id)
{
    return (id > 0 && id < 0x100) ? &gCharacterData[id - 1] : NULL;
}

const struct ClassData * GetClassData(int id)
{
    if (id == 0)
        return &sEmptyClass;
    return (id > 0 && id <= 0x7F) ? &gClassData[id - 1] : NULL;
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

struct Unit * GetUnitFromCharIdAndFaction(int charId, int faction)
{
    int i;
    int start = faction + 1;
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && u->pCharacterData->number == charId)
            return u;
    }
    return NULL;
}

void InitUnits(void)
{
    int i;
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));
    for (i = 0; i < 62; i++) { gUnitArrayBlue[i].index = (u8)(i + 1); gUnitArrayBlue[i].pClassData = &sEmptyClass; }
    for (i = 0; i < 50; i++) { gUnitArrayRed[i].index = (u8)(FACTION_RED + i + 1); gUnitArrayRed[i].pClassData = &sEmptyClass; }
    for (i = 0; i < 20; i++) { gUnitArrayGreen[i].index = (u8)(FACTION_GREEN + i + 1); gUnitArrayGreen[i].pClassData = &sEmptyClass; }
    for (i = 0; i < 5; i++) { gUnitArrayPurple[i].index = (u8)(FACTION_PURPLE + i + 1); gUnitArrayPurple[i].pClassData = &sEmptyClass; }
}

static void ClearNonBlueUnits(void)
{
    int i;
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));
    for (i = 0; i < 50; i++) { gUnitArrayRed[i].index = (u8)(FACTION_RED + i + 1); gUnitArrayRed[i].pClassData = &sEmptyClass; }
    for (i = 0; i < 20; i++) { gUnitArrayGreen[i].index = (u8)(FACTION_GREEN + i + 1); gUnitArrayGreen[i].pClassData = &sEmptyClass; }
    for (i = 0; i < 5; i++) { gUnitArrayPurple[i].index = (u8)(FACTION_PURPLE + i + 1); gUnitArrayPurple[i].pClassData = &sEmptyClass; }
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
            u->pClassData = &sEmptyClass;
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
        unit->pClassData = &sEmptyClass;
    }
}

void UnitChangeFaction(struct Unit * unit, int faction)
{
    struct Unit copy;
    struct Unit * dst;
    if (unit == NULL || unit->pCharacterData == NULL || UNIT_FACTION(unit) == faction)
        return;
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
    const struct CharacterData * cd;
    const struct ClassData * cl;

    if (d == NULL || d->charIndex == 0)
        return NULL;
    cd = GetCharacterData(d->charIndex);
    EXPECT(cd != NULL);
    cl = GetClassData(d->classIndex != 0 ? d->classIndex : cd->defaultClass);
    EXPECT(cl != NULL);

    faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE
            : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN : FACTION_RED;
    u = (faction == FACTION_BLUE) ? GetUnitFromCharId(d->charIndex) : NULL;
    if (u == NULL)
        u = AllocUnitForFaction(faction);
    EXPECT(u != NULL);

    u->pCharacterData = cd;
    u->pClassData = cl;
    u->level = d->level > 0 ? d->level : 1;
    u->maxHP = (s8)(cl->baseHP + cd->baseHP > 10 ? cl->baseHP + cd->baseHP : 24);
    u->curHP = u->maxHP;
    u->pow = (s8)(cl->basePow + cd->basePow > 1 ? cl->basePow + cd->basePow : 8);
    u->skl = (s8)(cl->baseSkl + cd->baseSkl > 1 ? cl->baseSkl + cd->baseSkl : 8);
    u->spd = (s8)(cl->baseSpd + cd->baseSpd > 1 ? cl->baseSpd + cd->baseSpd : 8);
    u->def = (s8)(cl->baseDef + cd->baseDef);
    u->res = (s8)(cl->baseRes + cd->baseRes);
    u->lck = (s8)cd->baseLck;
    u->xPos = d->xPosition;
    u->yPos = d->yPosition;
    u->ai1 = d->ai[0];
    u->ai2 = d->ai[1];
    for (k = 0; k < 8; k++)
    {
        u->ranks[k] = cl->baseRanks[k];
        if (cd->baseRanks[k] > u->ranks[k])
            u->ranks[k] = cd->baseRanks[k];
    }
    for (k = 0; k < 4; k++)
        u->items[k] = d->items[k] ? (u16)MakeNewItem(d->items[k]) : 0;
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
    if (unit != NULL && levelCount != 0)
        unit->pow = (s8)(unit->pow + levelCount);
}

bool UnitAddItem(struct Unit * u, int item)
{
    int i;
    if (u == NULL) return FALSE;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if (u->items[i] == 0) { u->items[i] = (u16)item; return TRUE; }
    return FALSE;
}

int GetUnitMaxHp(struct Unit * u) { return (u != NULL && u->maxHP > 0) ? u->maxHP : 20; }
int GetUnitCurrentHp(struct Unit * u) { return (u != NULL) ? u->curHP : 0; }
void SetUnitHp(struct Unit * u, int v) { if (u != NULL) u->curHP = (s8)v; }
int GetUnitItemCount(struct Unit * u)
{
    int i, c = 0;
    if (u == NULL) return 0;
    for (i = 0; i < UNIT_ITEM_COUNT; i++) if (u->items[i] != 0) c++;
    return c;
}
void UnitRemoveInvalidItems(struct Unit * u) { (void)u; }
void UnitRemoveItem(struct Unit * u, int slot) { if (u != NULL && slot >= 0 && slot < UNIT_ITEM_COUNT) u->items[slot] = 0; }
int GetConvoyItemSlot(int item) { (void)item; return -1; }
u16 * GetConvoyItemArray(void) { return sTestConvoyItems; }
bool8 HasConvoyAccess(void) { return TRUE; }
const char * GetWorldMapNodeName(u32 nodeId) { (void)nodeId; return GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_00); }
void Text_SetCursor(struct Text * text, int x) { (void)text; (void)x; }
void Text_SetColor(struct Text * text, int c) { (void)text; (void)c; }
void ClearText(struct Text * text) { (void)text; }
void PutText(struct Text * th, u16 * dst) { (void)th; (void)dst; }
void Text_DrawString(struct Text * th, const char * s) { (void)th; (void)s; }
void Text_Skip(struct Text * th, int x) { (void)th; (void)x; }
void InitText(struct Text * th, int w) { memset(th, 0, sizeof(*th)); th->tile_width = (u8)w; }
int GetStringTextLen(const char * s) { return (int)strlen(s) * 6; }
int GetStringTextCenteredPos(int x, const char * s) { (void)x; (void)s; return 8; }
void Text_InsertDrawString(struct Text * th, int x, int c, const char * s)
{
    /* Write non-zero 4bpp foreground nibbles into scratch so GradoChapterTitle_RenderToBuffer
     * visibly produces non-zero remapped title pixels for every valid title string! */
    (void)th; (void)x; (void)c;
    if (s != NULL && s[0] != '\0' && gActiveFont != NULL && gActiveFont->vramDest != NULL)
    {
        u32 * scratch = (u32 *)gActiveFont->vramDest;
        scratch[0] = 0x22222222u;
        scratch[8] = 0x33333333u;
    }
}
void InitTextFont(struct Font * f, void * d, int c, int t)
{
    memset(f, 0, sizeof(*f));
    f->vramDest = d;
    f->chr_counter = (u16)c;
    f->tileref = (u16)t;
    gActiveFont = f;
}
void SetTextFont(struct Font * f) { gActiveFont = f; }
void DrawIcon(u16 * dst, int iconId, int pal) { (void)dst; (void)iconId; (void)pal; }
void PutNumberOrBlank(u16 * dst, int color, int num) { (void)dst; (void)color; (void)num; }
void PutSpecialChar(u16 * dst, int color, int id) { (void)dst; (void)color; (void)id; }
void BG_Fill(void * bg, int val) { (void)bg; (void)val; }
void BG_EnableSyncByMask(int bg) { (void)bg; }
void Proc_Goto(ProcPtr proc, int label) { (void)proc; sLastProcGotoLabel = label; }
void Proc_Break(ProcPtr p) { (void)p; }
ProcPtr Proc_Start(const struct ProcCmd * s, ProcPtr p) { (void)s; (void)p; return NULL; }
ProcPtr Proc_StartBlocking(const struct ProcCmd * s, ProcPtr p) { (void)s; (void)p; return NULL; }
ProcPtr Proc_Find(const struct ProcCmd * s) { (void)s; return NULL; }
void Proc_End(ProcPtr p) { (void)p; }
void CallMapSupportEvent(u16 m, u16 t) { (void)m; (void)t; }
void InitTargets(int x, int y) { (void)x; (void)y; }
void AddTarget(int x, int y, int u, int t) { (void)x; (void)y; (void)u; (void)t; }
u8 MenuAlwaysEnabled(const struct MenuItemDef * d, int n) { (void)d; (void)n; return MENU_ENABLED; }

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

void StartArmoryScreen(struct Unit * u, u16 * l, ProcPtr p) { (void)u; (void)l; (void)p; }
void StartArmoryScreenOrphaned(struct Unit * u, u16 * l) { (void)u; (void)l; }
void StartVendorScreenOrphaned(struct Unit * u, u16 * l) { (void)u; (void)l; }
void StartSecretShopScreenOrphaned(struct Unit * u, u16 * l) { (void)u; (void)l; }
void SetEventId_08083D80(int eid) { SetFlag(eid); }
void StartBattleTalk(u16 m) { (void)m; }
static void RecordBattleQuoteText(u16 m);
void CallBattleQuoteEventInBattle(u16 m) { RecordBattleQuoteText(m); }
void EventEngine_CreateBattle(const u16 * ev)
{
    if (sAutoExecCalledEvent && ev != NULL)
        CallEvent(ev, EV_EXEC_CUTSCENE);
}
void ExpansionBgm_Start(int s, struct MusicPlayerInfo * p) { (void)s; (void)p; }
void PlaySoundEffect(int id) { (void)id; }
void SetBlendConfig(u16 e, u8 a, u8 b, u8 y) { (void)e; (void)a; (void)b; (void)y; }
bool IsUnitMagicSealed(struct Unit * u) { (void)u; return FALSE; }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
extern struct SMSHandle gSMSHandleArray[100];
UnitIconWait unit_icon_wait_table[0xD0];

void RegisterDataMove(const void * src, void * dst, int size)
{
    (void)src;
    (void)dst;
    (void)size;
}

int GetUnitSMSId(struct Unit * unit)
{
    if (unit == NULL || unit->pClassData == NULL)
        return 0;
    return unit->pClassData->SMSId;
}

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
        if (!UNIT_IS_VALID(u))
            continue;
        if ((u->state & (US_DEAD | US_HIDDEN)) != 0)
            continue;
        if (u->xPos < 0 || u->yPos < 0 || u->xPos >= maxX || u->yPos >= maxY)
            continue;
        if (i > FACTION_RED && gPlaySt.chapterVisionRange != 0
            && gBmMapFog[u->yPos][u->xPos] == 0)
        {
            u->state |= US_BIT9;
            continue;
        }
        sTestBmMapUnitRows[u->yPos][u->xPos] = (u8)i;
    }
}

void SetCursorMapPosition(int x, int y) { gBmSt.playerCursor.x = (s16)x; gBmSt.playerCursor.y = (s16)y; }
int Div(int a, int b) { return b != 0 ? (a / b) : 0; }
void CpuSet(const void * s, void * d, u32 m)
{
    u32 count = m & 0x1FFFFFu;
    u32 i;
    if (s == NULL || d == NULL || count == 0)
        return;
    if (m & CPU_SET_32BIT)
    {
        const u32 * src = (const u32 *)s;
        u32 * dst = (u32 *)d;
        if (m & CPU_SET_SRC_FIXED)
            for (i = 0; i < count; i++) dst[i] = *src;
        else
            for (i = 0; i < count; i++) dst[i] = src[i];
    }
    else
    {
        const u16 * src = (const u16 *)s;
        u16 * dst = (u16 *)d;
        if (m & CPU_SET_SRC_FIXED)
            for (i = 0; i < count; i++) dst[i] = *src;
        else
            for (i = 0; i < count; i++) dst[i] = src[i];
    }
}
void CpuFastSet(const void * s, void * d, u32 m) { CpuSet(s, d, m | CPU_SET_32BIT); }
void Decompress(void const * s, void * d) { (void)s; (void)d; }
int BattleEventEngineExists(void) { return 0; }
void CopyToPaletteBuffer(const void * s, int b, int sz) { (void)s; (void)b; (void)sz; }
void RefreshAllies(void) {}
void RefreshTerrainBmMap(void) {}
static int sTestNextRn100 = 50;
int NextRN_100(void) { return sTestNextRn100; }
int GetUnitLuck(struct Unit * unit) { return unit != NULL ? (int)unit->lck : 0; }
void CallChestOpeningEvent(u16 id, u16 item) { (void)id; (void)item; }
void CallGameOverEvent(void) { sGameOverEventCalled++; SetFlag(EVFLAG_GAMEOVER); }
CONST_DATA EventScr EventScr_GameOver[] = { ENDA };
CONST_DATA EventListScr EventScr_CommonPrep[] = { 0 };
CONST_DATA EventListScr EventScr_SkirmishCommonEnd[] = { 0 };

/* Wrapper for GetAvailableTileEventCommand so shop-usability probes work cleanly */
int __real_GetAvailableTileEventCommand(s8 x, s8 y);
int __wrap_GetAvailableTileEventCommand(s8 x, s8 y)
{
    if (sForcedTileCmd != 0)
        return sForcedTileCmd;
    return __real_GetAvailableTileEventCommand(x, y);
}

static u8 ResolveChapterTileTerrain(u8 ch, u16 baseTile)
{
    u32 idx = (u32)(baseTile >> 2);
    EXPECT(ch < 22u && idx < 1024u);
    return kGradoAllTileConfigTerrains[kGradoChapterTileConfigSlot[ch]][idx];
}

static u16 GetChapterClosedChestTile(u8 ch)
{
    u8 tcNum = (ch < 22u) ? kGradoChapterTileConfigNum[ch] : 1u;
    if (tcNum == 2u) return 0x0104u; /* TC2 idx 65 -> TERRAIN_CHEST_FULL */
    if (tcNum == 5u) return 0x0184u; /* TC5 idx 97 -> TERRAIN_CHEST_FULL */
    return 0x0084u;                  /* TC1/TC3/TC4/TC8 idx 33 -> TERRAIN_CHEST_FULL */
}

static u8 GetChapterVisitOpenTerrain(u8 ch)
{
    u8 tcNum = (ch < 22u) ? kGradoChapterTileConfigNum[ch] : 1u;
    if (ch == GRADO_CHAPTER_CH17)
        return TERRAIN_PILLAR;
    return (tcNum == 3u || tcNum == 10u) ? TERRAIN_STAIRS : TERRAIN_VILLAGE_REGULAR;
}

static u8 GetChapterVisitClosedTerrain(u8 ch)
{
    u8 tcNum = (ch < 22u) ? kGradoChapterTileConfigNum[ch] : 1u;
    if (ch == GRADO_CHAPTER_CH17)
        return TERRAIN_FLOOR_MAGIC;
    return (tcNum == 3u || tcNum == 10u) ? TERRAIN_FLOOR_REGULAR : TERRAIN_VILLAGE_CLOSED;
}

static u8 ResolveTileConfig1Terrain(u16 baseTile)
{
    return ResolveChapterTileTerrain(gPlaySt.chapterIndex, baseTile);
}

static u16 LookupChapterMarVillageBaseTile(u8 ch, s8 x, s8 y)
{
    int i;
    for (i = 0; i < kGradoVillageMarTileCount; i++)
    {
        if (kGradoVillageMarTiles[i].chapterIndex == ch
            && kGradoVillageMarTiles[i].x == x
            && kGradoVillageMarTiles[i].y == y)
            return kGradoVillageMarTiles[i].baseTile;
    }
    FailTest("missing .mar base tile entry for village coordinate", __LINE__);
    return 0;
}

static int ApplyMapChangeEntryToGrid(const struct MapChange * mc)
{
    const u16 * tileIt;
    int dy, dx;

    if (mc == NULL || mc->data == NULL || mc->xSize == 0 || mc->ySize == 0)
        return 0;

    tileIt = (const u16 *)mc->data;
    for (dy = 0; dy < mc->ySize; dy++)
    {
        for (dx = 0; dx < mc->xSize; dx++)
        {
            u16 tv = *tileIt++;
            int tx = mc->xOrigin + dx;
            int ty = mc->yOrigin + dy;
            if (tv != 0 && tx >= 0 && ty >= 0 && tx < 32 && ty < 32)
            {
                sTestBmMapBaseTileRows[ty][tx] = tv;
                sTestBmMapTerrainRows[ty][tx] = ResolveTileConfig1Terrain(tv);
            }
        }
    }
    return 1;
}

static int ApplyAndValidateTileMapChange(const struct MapChange * mc, u16 initialTile, s8 x, s8 y, u8 expectTerrain)
{
    if (mc == NULL || mc->data == NULL)
        return 0;
    if (x < mc->xOrigin || y < mc->yOrigin
        || x >= mc->xOrigin + mc->xSize || y >= mc->yOrigin + mc->ySize)
        return 0;

    sTestBmMapBaseTileRows[y][x] = initialTile;
    sTestBmMapTerrainRows[y][x] = ResolveTileConfig1Terrain(initialTile);
    if (!ApplyMapChangeEntryToGrid(mc))
        return 0;
    if (sTestBmMapBaseTileRows[y][x] == 0 || sTestBmMapBaseTileRows[y][x] == initialTile)
        return 0;
    if (sTestBmMapTerrainRows[y][x] != expectTerrain)
        return 0;
    return 1;
}

void CallTileChangeEvent(u16 id)
{
    const struct MapChange * mc = (const struct MapChange *)GetChapterMapChangesPointer(gPlaySt.chapterIndex);
    sTileChangeCallCount++;
    sLastTileChangeId = (int)id;
    EXPECT(mc != NULL);
    while (mc->id >= 0)
    {
        if ((u16)mc->id == id)
        {
            EXPECT(ApplyMapChangeEntryToGrid(mc) == 1);
            return;
        }
        mc++;
    }
    FailTest("CallTileChangeEvent received invalid map change id", __LINE__);
}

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

int StringCompare(const char * a, const char * b) { return strcmp(a, b) == 0; }
u32 GetPartyGoldAmount(void) { return gPlaySt.partyGoldAmount; }
void SetPartyGoldAmount(s32 amt) { gPlaySt.partyGoldAmount = (u32)amt; }
u32 GetGameClock(void) { return (u32)sTestGameClock; }
void SetGameTime(int v) { sTestGameClock = v; }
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
static u32 Host_VerifySramValueFast(void const * s, u8 v, u32 sz)
{
    const u8 * p = (const u8 *)s;
    u32 i;
    for (i = 0; i < sz; i++)
        if (p[i] != v) return 1u;
    return 0u;
}
void (*ReadSramFast)(void const *, void *, u32) = Host_ReadSramFast;
u32 (*VerifySramFast)(void const *, void *, u32) = Host_VerifySramFast;
u32 (*VerifySramValueFast)(void const *, u8, u32) = Host_VerifySramValueFast;
void SetSramFastFunc(void)
{
    ReadSramFast = Host_ReadSramFast;
    VerifySramFast = Host_VerifySramFast;
    VerifySramValueFast = Host_VerifySramValueFast;
}
void WriteSramFast(const u8 * s, u8 * d, u32 sz) { memcpy(d, s, sz); }
u32 WriteAndVerifySramFast(void const * s, void * d, u32 sz) { memcpy(d, s, sz); return 0u; }
u32 ComputeChecksum32(const u32 * b, int sz)
{
    const u16 * p = (const u16 *)b;
    u16 a = 0, x = 0;
    int i;
    for (i = 0; i + 1 < sz; i += 2) { a = (u16)(a + p[i / 2]); x = (u16)(x ^ p[i / 2]); }
    return (u32)a | ((u32)x << 16);
}
void * __wrap_SramOffsetToAddr(u16 o) { return (void *)(sTestSram + o); }
u16 __wrap_SramAddrToOffset(void * a) { return (u16)((u8 *)a - sTestSram); }

/* =========================================================================
 * Real EventScr Bytecode Interpreter
 * ========================================================================= */
enum FocusOpKind
{
    FOCUS_OP_CAMERA_CHAR = 1,
    FOCUS_OP_CURSOR_CHAR = 2,
    FOCUS_OP_STALL       = 3,
    FOCUS_OP_CURSOR_END  = 4,
    FOCUS_OP_TEXT        = 5,
};

struct FocusStep
{
    u8 kind;
    u16 arg;
};

enum BgmOpKind
{
    BGM_OP_MUSC  = 1,
    BGM_OP_MUSS  = 2,
    BGM_OP_MURE  = 3,
    BGM_OP_STAL  = 4,
    BGM_OP_TEXT  = 5,
    BGM_OP_BGM13 = 6,
};

struct BgmStep
{
    u8 kind;
    u16 arg;
};

struct ExecTrace
{
    u16 textShown[96];
    int textCount;
    int textCountBeforePrep;
    int prepHit;
    int load1Count;
    int load1BeforePrep;
    int load1SilentSkipCount;
    int mussCount;
    int mussBeforePrep;
    u16 lastMussSong;
    u16 activeBgm;
    u16 mussInterruptedSong;
    int muscBeforePrep;
    int mureCount;
    int mureBeforePrep;
    int simulateSkip;
    int stopAtPrep;
    int mnc2Target;
    int hitCredits;
    int gameOverHit;
    int itemsGiven;
    int goldPopupCount;
    u32 goldPopupTotal;
    struct FocusStep focusSteps[32];
    int focusStepCount;
    int focusCountBeforePrep;
    struct BgmStep bgmSteps[128];
    int bgmStepCount;
    int firstFaduSeen;
    int hasSpritesAtFirstFadu;
};

static void RecordFocusStep(struct ExecTrace * tr, u8 kind, u16 arg)
{
    if (tr != NULL && tr->focusStepCount < 32)
    {
        tr->focusSteps[tr->focusStepCount].kind = kind;
        tr->focusSteps[tr->focusStepCount].arg = arg;
        tr->focusStepCount++;
    }
}

static void RecordBgmStep(struct ExecTrace * tr, u8 kind, u16 arg)
{
    if (tr != NULL && tr->bgmStepCount < 128)
    {
        tr->bgmSteps[tr->bgmStepCount].kind = kind;
        tr->bgmSteps[tr->bgmStepCount].arg = arg;
        tr->bgmStepCount++;
    }
}

static struct ExecTrace * sActiveTrace = NULL;

static void RecordBattleQuoteText(u16 m)
{
    if (sActiveTrace != NULL && sActiveTrace->textCount < 96)
        sActiveTrace->textShown[sActiveTrace->textCount++] = m;
}

static void RunEventScr(const EventScr * scr, struct ExecTrace * tr);

void CallEvent(const u16 * ev, u8 t)
{
    (void)t;
    if (sAutoExecCalledEvent && ev != NULL)
    {
        if (sActiveTrace != NULL)
        {
            RunEventScr((const EventScr *)ev, sActiveTrace);
        }
        else
        {
            struct ExecTrace subTr;
            memset(&subTr, 0, sizeof(subTr));
            subTr.mnc2Target = -1;
            RunEventScr((const EventScr *)ev, &subTr);
        }
    }
}

static int CountTextShown(const struct ExecTrace * tr, u16 msgId)
{
    int i, c = 0;
    for (i = 0; i < tr->textCount; i++)
        if (tr->textShown[i] == msgId) c++;
    return c;
}

static const EventScr * FindLabel(const EventScr * base, u16 labelId)
{
    const EventScr * p = base;
    int guard = 0;
    while (guard++ < 2048)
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

    EXPECT(scr != NULL);
    while (steps++ < 2048)
    {
        u16 w0 = (u16)(p[0] & 0xFFFFu);
        u16 arg0 = (u16)((p[0] >> 16) & 0xFFFFu);
        u8 op = (u8)(w0 >> 8);
        u8 sz = (u8)((w0 >> 4) & 0xF);
        u8 sub = (u8)(w0 & 0xF);
        int words = (sz >= 2) ? (sz / 2) : 1;
        EXPECT(sz != 0);

        if (op == EV_CMD_END && sub == EVSUBCMD_ENDA)
            break;
        else if (op == EV_CMD_BGMOVERWRITE)
        {
            if (sub == EVSUBCMD_MUSS)
            {
                if (!tr->simulateSkip)
                {
                    tr->mussCount++;
                    tr->lastMussSong = arg0;
                    tr->mussInterruptedSong = tr->activeBgm;
                    if (tr->prepHit == 0)
                        tr->mussBeforePrep++;
                    RecordBgmStep(tr, BGM_OP_MUSS, arg0);
                }
            }
            else if (sub == EVSUBCMD_MURE)
            {
                tr->mureCount++;
                if (tr->prepHit == 0)
                    tr->mureBeforePrep++;
                RecordBgmStep(tr, BGM_OP_MURE, arg0);
            }
            p += words;
        }
        else if (op == EV_CMD_BGMCHANGE_12)
        {
            if (!tr->simulateSkip)
            {
                s16 songArg = (s16)arg0;
                u16 resolved = (u16)((songArg < 0) ? gEventSlots[EVT_SLOT_2] : (u32)(u16)songArg);
                tr->activeBgm = (resolved == 0x7FFFu) ? 0u : resolved;
                if (tr->prepHit == 0)
                    tr->muscBeforePrep++;
                RecordBgmStep(tr, BGM_OP_MUSC, resolved);
            }
            p += words;
        }
        else if (op == EV_CMD_BGMCHANGE_13)
        {
            s16 songArg = (s16)arg0;
            u16 resolved = (u16)((songArg < 0) ? gEventSlots[EVT_SLOT_2] : (u32)(u16)songArg);
            if (resolved == 0x7FFFu)
            {
                /* Mirror Event13_BgmFadeIn: INT16_MAX fades out both BGM1 and BGM2 even when skipping. */
                tr->activeBgm = 0u;
                RecordBgmStep(tr, BGM_OP_BGM13, resolved);
            }
            else if (!tr->simulateSkip)
            {
                tr->activeBgm = resolved;
                if (tr->prepHit == 0)
                    tr->muscBeforePrep++;
                RecordBgmStep(tr, BGM_OP_BGM13, resolved);
            }
            p += words;
        }
        else if (op == EV_CMD_FADE)
        {
            /* Mirror real Event17_Fade (sub==0 == FADU): snapshot whether unit sprites are
             * already linked into real src/bmudisp.c::gSMSHandleArray at first fade-in! */
            if (sub == 0 && tr->firstFaduSeen == 0)
            {
                tr->firstFaduSeen = 1;
                tr->hasSpritesAtFirstFadu = (gSMSHandleArray[0].pNext != NULL) ? 1 : 0;
            }
            p += words;
        }
        else if (op == EV_CMD_LABEL || op == EV_CMD_EVBITMODIFY
                 || op == EV_CMD_BGMVOLUMECHANGE
                 || op == EV_CMD_COLORFADE
                 || op == EV_CMD_SETTEXTTYPE || op == EV_CMD_CONTINUETEXT
                 || op == EV_CMD_CLEARSCREEN || op == EV_CMD_PLAYSE
                 || op == EV_CMD_EARTHQUAKE
                 || op == EV_CMD_SHOWBG || op == EV_CMD_CLEARTEXTBOX
                 || op == EV_CMD_MOVE_CURSOR)
        {
            p += words;
        }
        else if (op == EV_CMD_STALL)
        {
            if (!tr->simulateSkip)
            {
                RecordFocusStep(tr, FOCUS_OP_STALL, arg0);
                RecordBgmStep(tr, BGM_OP_STAL, arg0);
            }
            p += words;
        }
        else if (op == EV_CMD_CAMERACONTROL)
        {
            if (sub == EVSUBCMD_CAMERA_CHAR || sub == EVSUBCMD_CAMERA2_CHAR)
            {
                /* Mirror real src/eventscr.c::Event26_CameraControl + TC-GRADO-CURSOR-VISIBLE-001:
                 * every character camera focus MUST target an alive, unhidden unit rendered on map! */
                EXPECT(Grado_IsUnitVisibleOnMap((u8)arg0));
                if (!tr->simulateSkip)
                    RecordFocusStep(tr, FOCUS_OP_CAMERA_CHAR, arg0);
            }
            p += words;
        }
        else if (op == EV_CMD_DISPLAYCURSOR)
        {
            if (!tr->simulateSkip)
            {
                if (sub == EVSUBCMD_CURSOR_UNIT || sub == EVSUBCMD_CURSOR_FLASHING_UNIT)
                {
                    /* Mirror real src/eventscr.c::Event3B_DisplayCursor + TC-GRADO-CURSOR-VISIBLE-001:
                     * CUMO_CHAR MUST never highlight an empty/unloaded/hidden/unrefreshed tile! */
                    EXPECT(Grado_IsUnitVisibleOnMap((u8)arg0));
                    RecordFocusStep(tr, FOCUS_OP_CURSOR_CHAR, arg0);
                }
                else if (sub == EVSUBCMD_CURE)
                {
                    RecordFocusStep(tr, FOCUS_OP_CURSOR_END, 0);
                }
            }
            p += words;
        }
        else if (op == EV_CMD_EVSET)
        {
            if (sub == EVSUBCMD_ENUT)
                SetFlag(arg0);
            else if (sub == EVSUBCMD_ENUF)
                ClearFlag(arg0);
            else if (sub == EVSUBCMD_EVBIT_T && arg0 < 32)
                sEvBits |= (1u << arg0);
            else if (sub == EVSUBCMD_EVBIT_F && arg0 < 32)
                sEvBits &= ~(1u << arg0);
            p += words;
        }
        else if (op == EV_CMD_EVCHECK)
        {
            if (sub == EVSUBCMD_CHECK_EVENTID)
                gEventSlots[EVT_SLOT_C] = CheckFlag(arg0) ? 1u : 0u;
            else if (sub == EVSUBCMD_CHECK_EVBIT)
                gEventSlots[EVT_SLOT_C] = (arg0 < 32 && (sEvBits & (1u << arg0))) ? 1u : 0u;
            p += words;
        }
        else if (op == EV_CMD_SVAL)
        {
            if (arg0 < EVENT_SLOT_COUNT)
                gEventSlots[arg0] = (u32)p[1];
            p += words;
        }
        else if (op == EV_CMD_CALL)
        {
            const EventScr * target = (const EventScr *)(uintptr_t)p[1];
            EXPECT(target != NULL);
            if (target == EventScr_GameOver)
            {
                tr->gameOverHit = 1;
                SetFlag(EVFLAG_GAMEOVER);
            }
            else if (target == (const EventScr *)EventScr_CommonPrep)
            {
                /* Prep-screen placeholder in host harness: snapshot pre-prep trace counts
                 * and clear skip state (matching EventScr_Ch16A_13 -> EVBIT_F(2)). */
                if (tr->prepHit == 0)
                {
                    tr->textCountBeforePrep = tr->textCount;
                    tr->focusCountBeforePrep = tr->focusStepCount;
                }
                tr->prepHit++;
                if (tr->stopAtPrep)
                    break;
                tr->simulateSkip = 0;
            }
            else
            {
                RunEventScr(target, tr);
            }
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
            if (take)
            {
                const EventScr * dst = FindLabel(base, arg0);
                EXPECT(dst != NULL);
                p = dst;
            }
            else
            {
                p += words;
            }
        }
        else if (op == EV_CMD_ASMC)
        {
            void (*fn)(ProcPtr) = (void (*)(ProcPtr))(uintptr_t)p[1];
            EXPECT(fn != NULL);
            /* Mirror real Event0D_AsmCall: sub==1 (ASMC2) is suppressed while skipping;
             * sub==0 (ASMC) executes unconditionally even during START skip. */
            if (!(sub == 1 && tr->simulateSkip))
                fn(NULL);
            p += words;
        }
        else if (op == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            if (!tr->simulateSkip)
            {
                if (tr->textCount < 96)
                    tr->textShown[tr->textCount++] = arg0;
                RecordFocusStep(tr, FOCUS_OP_TEXT, arg0);
                RecordBgmStep(tr, BGM_OP_TEXT, arg0);
            }
            p += words;
        }
        else if (op == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_REMA)
        {
            p += words;
        }
        else if (op == EV_CMD_ENDTEXT)
        {
            gEventSlots[EVT_SLOT_C] = 0;
            p += words;
        }
        else if (op == EV_CMD_TILE_CHANGE)
        {
            if (sub == EVSUBCMD_TILECHANGE)
                CallTileChangeEvent(arg0);
            p += words;
        }
        else if (op == EV_CMD_GIVEITEM)
        {
            struct Unit * recipient = (arg0 == (u16)CHAR_EVT_ACTIVE_UNIT) ? gActiveUnit : GetUnitFromCharId(arg0);
            if (sub == EVSUBCMD_GIVEITEMTOMAIN)
            {
                EXPECT(recipient != NULL && UNIT_FACTION(recipient) == FACTION_BLUE);
                gPlaySt.partyGoldAmount += gEventSlots[EVT_SLOT_3];
                tr->goldPopupCount++;
                tr->goldPopupTotal += gEventSlots[EVT_SLOT_3];
            }
            else if (sub == EVSUBCMD_GIVEITEMTO)
            {
                if (recipient != NULL && gEventSlots[EVT_SLOT_3] != 0)
                    UnitAddItem(recipient, (int)MakeNewItem((int)gEventSlots[EVT_SLOT_3]));
                tr->itemsGiven++;
            }
            p += words;
        }
        else if (op == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC2)
        {
            tr->mnc2Target = (int)arg0;
            sMnc2Fired = 1;
            sLastMnc2Chapter = (int)arg0;
            gPlaySt.chapterIndex = (u8)arg0;
            p += words;
        }
        else if (op == EV_CMD_CHECKSTATE && sub == EVSUBCMD_CHECK_EXISTS)
        {
            gEventSlots[EVT_SLOT_C] = (GetUnitFromCharId((int)arg0) != NULL) ? 1u : 0u;
            p += words;
        }
        else if (op == EV_CMD_CHECKSTATE && sub == EVSUBCMD_CHECK_ALIVE)
        {
            struct Unit * u = GetUnitFromCharId((int)arg0);
            gEventSlots[EVT_SLOT_C] = (u != NULL && (u->state & US_DEAD) == 0) ? 1u : 0u;
            p += words;
        }
        else if (op == EV_CMD_LOADUNIT && (sub == EVSUBCMD_LOAD1 || sub == EVSUBCMD_LOAD2))
        {
            const struct UnitDefinition * defs = (const struct UnitDefinition *)(uintptr_t)p[1];
            const struct UnitDefinition * d;
            EXPECT(defs != NULL);
            for (d = defs; d->charIndex != 0; d++)
            {
                struct Unit * existing = (d->allegiance == FACTION_ID_BLUE)
                    ? GetUnitFromCharId(d->charIndex)
                    : NULL;
                if (existing != NULL)
                {
                    /* Mirror real Event2C_LoadUnits / ShouldUNITBeLoaded(arg0=0) & LoadUnit_0:
                     * never resurrect US_DEAD allies under restriction 0 and never duplicate existing allies. */
                    if (arg0 == 0 && (existing->state & US_DEAD) != 0)
                        continue;
                    existing->xPos = d->xPosition;
                    existing->yPos = d->yPosition;
                    existing->state &= ~US_HIDDEN;
                }
                else
                {
                    LoadUnit(d);
                }
            }
            /* Mirror real Event2C_LoadUnits -> MoveUnitExt -> RefreshEntityBmMaps + RefreshUnitSprites. */
            RefreshEntityBmMaps();
            RefreshUnitSprites();
            tr->load1Count++;
            if (tr->prepHit == 0)
                tr->load1BeforePrep++;
            if (tr->simulateSkip)
                tr->load1SilentSkipCount++;
            p += words;
        }
        else if (op == EV_CMD_CHANGESTATE && sub == EVSUBCMD_DISA)
        {
            struct Unit * u = GetUnitFromCharId((int)arg0);
            if (u != NULL)
            {
                ClearUnit(u);
                RefreshEntityBmMaps();
                RefreshUnitSprites();
            }
            p += words;
        }
        else if (op == EV_CMD_MOVEUNIT || op == EV_CMD_ENUN)
        {
            p += words;
        }
        else if (op == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC4)
        {
            tr->hitCredits = 1;
            sMnc4Reached = 1;
            p += words;
        }
        else
        {
            fprintf(stderr, "M10 unsupported EventScr opcode 0x%02X sub 0x%X\n", op, sub);
            FailTest("unsupported EventScr opcode", __LINE__);
        }
    }
    EXPECT(steps < 2048);
}

/* =========================================================================
 * World & SRAM helpers
 * ========================================================================= */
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

static void ResetCampaignStart(void)
{
    int y;
    ResetTestSram();
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&gGMData, 0, sizeof(gGMData));
    ClearPidStats();
    memset(gChapterStats, 0, sizeof(gChapterStats));
    memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
    gActiveUnit = NULL;
    sMenuQueueLen = 0;
    sMenuQueuePos = 0;
    sLastProcGotoLabel = -1;
    sTileChangeCallCount = 0;
    sLastTileChangeId = -1;
    sAutoExecCalledEvent = 0;
    sGameOverEventCalled = 0;
    sMnc2Fired = 0;
    sLastMnc2Chapter = -1;
    sMnc4Reached = 0;
    sActiveTrace = NULL;
    sEvBits = 0u;
    sForcedTileCmd = 0;

    for (y = 0; y < 32; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
        sTestBmMapFogPtrs[y] = sTestBmMapFogRows[y];
        sTestBmMapBaseTilePtrs[y] = sTestBmMapBaseTileRows[y];
        memset(sTestBmMapUnitRows[y], 0, sizeof(sTestBmMapUnitRows[y]));
        memset(sTestBmMapTerrainRows[y], TERRAIN_PLAINS, sizeof(sTestBmMapTerrainRows[y]));
        memset(sTestBmMapFogRows[y], 1, sizeof(sTestBmMapFogRows[y]));
        memset(sTestBmMapBaseTileRows[y], 0, sizeof(sTestBmMapBaseTileRows[y]));
    }

    InitUnits();
    ResetUnitSprites();
    memset(gSMSHandleArray, 0, sizeof(gSMSHandleArray));
    gBmMapSize.x = 26;
    gBmMapSize.y = 20;
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    gPlaySt.chapterModeIndex = CHAPTER_MODE_COMMON;
    gPlaySt.config.controller = 1; /* Normal difficulty */
    gPlaySt.partyGoldAmount = 0;
    ResetPermanentFlags();
    EXPECT(CheckFlag(GRADO_INTERNAL_GUIDE_TRUTH) == 1);
    EXPECT(GradoState_ValidateCampaign() == GRADO_ALLOCATION_VALID);
}

static int CountBlueUnitsAll(void)
{
    int i, c = 0;
    for (i = 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u))
            c++;
    }
    return c;
}

static int CountBlueUnitsAlive(void)
{
    int i, c = 0;
    for (i = 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD))
            c++;
    }
    return c;
}

/* Real SRAM Save -> RAM Wipe -> GradoState_LoadNativeSave(GRADO_LOAD_NORMAL) -> ReadGameSave
 * roundtrip proving engine-driven MNC2 transitions and complete state, gold, unit roster,
 * and support carryover across chapters — NEVER overwrites gPlaySt.chapterIndex! */
static int SaveAndReloadBetweenChapters(u8 expectedNextChapter)
{
    u32 savedGold = gPlaySt.partyGoldAmount;
    int savedBlueCount = CountBlueUnitsAll();
    u8 savedPerm[GRADO_STATE_PERMANENT_BYTES];
    struct GradoStateLoadDiagnostic diag;
    enum GradoStateLoadResult loadRes;
    u8 engineNextChapter;

    EXPECT(sMnc2Fired == 1);
    EXPECT(sLastMnc2Chapter == (int)expectedNextChapter);
    engineNextChapter = gPlaySt.chapterIndex;
    EXPECT(engineNextChapter == expectedNextChapter);

    memcpy(savedPerm, gPermanentFlagBits, sizeof(savedPerm));
    WriteGameSave(SAVE_ID_GAME0);

    /* Wipe live RAM (including production BWL gPidStatsData & gChapterStats!)
     * to prove everything — including death locations — truly reloads from SRAM */
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gPidStatsData, 0, sizeof(gPidStatsData));
    memset(gChapterStats, 0, sizeof(gChapterStats));
    InitUnits();

    memset(&diag, 0, sizeof(diag));
    loadRes = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
    EXPECT(loadRes == GRADO_STATE_LOAD_VALID);
    EXPECT(diag.result == GRADO_STATE_LOAD_VALID);

    EXPECT(gPlaySt.chapterIndex == engineNextChapter);
    EXPECT(gPlaySt.chapterIndex == expectedNextChapter);
    EXPECT(gPlaySt.partyGoldAmount == savedGold);
    EXPECT(CountBlueUnitsAll() == savedBlueCount);
    EXPECT(memcmp(gPermanentFlagBits, savedPerm, sizeof(savedPerm)) == 0);
    ClearNonBlueUnits();
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    sMnc2Fired = 0;
    sLastMnc2Chapter = -1;
    return 1;
}

static int SaveAndReloadAfterMnc4(u8 expectedFinalChapter)
{
    u32 savedGold = gPlaySt.partyGoldAmount;
    int savedBlueCount = CountBlueUnitsAll();
    u8 savedPerm[GRADO_STATE_PERMANENT_BYTES];
    struct GradoStateLoadDiagnostic diag;
    enum GradoStateLoadResult loadRes;

    EXPECT(sMnc4Reached == 1);
    EXPECT(gPlaySt.chapterIndex == expectedFinalChapter);

    memcpy(savedPerm, gPermanentFlagBits, sizeof(savedPerm));
    WriteGameSave(SAVE_ID_GAME0);

    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gPidStatsData, 0, sizeof(gPidStatsData));
    memset(gChapterStats, 0, sizeof(gChapterStats));
    InitUnits();

    memset(&diag, 0, sizeof(diag));
    loadRes = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
    EXPECT(loadRes == GRADO_STATE_LOAD_VALID);
    EXPECT(diag.result == GRADO_STATE_LOAD_VALID);

    EXPECT(gPlaySt.chapterIndex == expectedFinalChapter);
    EXPECT(gPlaySt.partyGoldAmount == savedGold);
    EXPECT(CountBlueUnitsAll() == savedBlueCount);
    EXPECT(memcmp(gPermanentFlagBits, savedPerm, sizeof(savedPerm)) == 0);
    ClearNonBlueUnits();
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    return 1;
}

/* =========================================================================
 * 64-bit-safe EventListScr Trigger Dispatchers
 * (Mirrors src/eventinfo.c & native_flags.c on real compiled EventListScr[]
 *  tables where sizeof(EventListScr) == sizeof(uintptr_t) == 8 on x86_64.)
 * ========================================================================= */
extern int GradoCh04_IsEvacuationComplete(void);

static int EventListCmdWordLen(u16 cmdId)
{
    switch (cmdId)
    {
        case EVT_LIST_CMD_END:
            return 1;
        case EVT_LIST_CMD_CHAR:
        case EVT_LIST_CMD_CHARASM:
        case EVT_LIST_CMD_F:
        case EVT_LIST_CMD_10:
            return 4;
        default:
            return 3;
    }
}

static int HostDispatchEventList(const EventListScr * list, s8 tileX, s8 tileY, int tileMode)
{
    const EventListScr * p = list;
    int fired = 0;
    int guard = 0;

    while (p != NULL && guard++ < 256)
    {
        u16 cmdId = (u16)(p[0] & 0xFFFFu);
        u16 entFlag = (u16)((p[0] >> 16) & 0xFFFFu);
        int wlen = EventListCmdWordLen(cmdId);

        if (cmdId == EVT_LIST_CMD_END)
            break;

        if (!CheckFlag(entFlag))
        {
            int matched = 0;
            u32 arg = (u32)p[2];

            if (!tileMode)
            {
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
                    if (maxTurn == 0)
                        maxTurn = turn;
                    else if (maxTurn == 0xFF)
                        maxTurn = 0x7FFFFFFF;
                    if (turn <= gPlaySt.chapterTurnNumber
                        && gPlaySt.chapterTurnNumber <= maxTurn
                        && gPlaySt.faction == faction)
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
                else if (cmdId == EVT_LIST_CMD_E)
                {
                    s8 (*condFn)(struct EventInfo *) = (s8 (*)(struct EventInfo *))(uintptr_t)p[2];
                    if (condFn != NULL && condFn(NULL) != 0)
                        matched = 1;
                }
                else
                {
                    fprintf(stderr, "M10 unsupported EventListScr cmd 0x%04X\n", cmdId);
                    FailTest("unsupported EventListScr cmd", __LINE__);
                }

                if (matched && p[1] != 0)
                {
                    SetFlag(entFlag);
                    if ((intptr_t)p[1] != EVENT_NOSCRIPT)
                        CallEvent((const u16 *)(uintptr_t)p[1], EV_EXEC_CUTSCENE);
                    fired++;
                    if (sMnc2Fired || sMnc4Reached)
                        break;
                }
            }
            else if (cmdId == EVT_LIST_CMD_LOCA || cmdId == EVT_LIST_CMD_VILL)
            {
                s8 x = (s8)(arg & 0xFFu);
                s8 y = (s8)((arg >> 8) & 0xFFu);
                u16 tileCmd = (u16)((arg >> 16) & 0xFFFFu);

                if (x == tileX && y == tileY)
                {
                    if (tileMode == 2)
                        return (int)tileCmd;
                    if (tileMode == 1 && tileCmd == TILE_COMMAND_SEIZE)
                    {
                        SetFlag(entFlag);
                        if (p[1] != 0 && (intptr_t)p[1] != EVENT_NOSCRIPT)
                            CallEvent((const u16 *)(uintptr_t)p[1], EV_EXEC_CUTSCENE);
                        return 1;
                    }
                    if (tileMode == 3 && cmdId == EVT_LIST_CMD_VILL && tileCmd == TILE_COMMAND_VISIT)
                    {
                        int mcId;
                        EXPECT(gActiveUnit != NULL && gActiveUnit->pCharacterData != NULL);
                        gBmMapUnit[y][x] = gActiveUnit->pCharacterData->number;
                        ClearActiveEventRegistry();
                        SetFlag(entFlag);
                        RegisterEventActivation((u32)(uintptr_t)p[1], entFlag);
                        EXPECT(p[1] != 0 && (intptr_t)p[1] != EVENT_NOSCRIPT);
                        CallEvent((const u16 *)(uintptr_t)p[1], EV_EXEC_CUTSCENE);
                        /* Mirrors src/eventinfo.c:EvCheck06_VILL (givenMoney = 3) ->
                         * StartAvailableTileEvent's CallTileChangeEvent(GetMapChangeIdAt(x, y)) */
                        mcId = GetMapChangeIdAt(x, y);
                        EXPECT(mcId >= 0);
                        CallTileChangeEvent((u16)mcId);
                        return 1;
                    }
                    return 0;
                }
            }
        }
        p += wlen;
    }
    return tileMode == 2 ? 0 : fired;
}

static int HostGetAvailableTileEventCommand(s8 x, s8 y)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    EXPECT(grp != NULL);
    return HostDispatchEventList(grp->locationBasedEvents, x, y, 2);
}

static void HostStartAvailableSeizeEvent(s8 x, s8 y)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    EXPECT(grp != NULL);
    HostDispatchEventList(grp->locationBasedEvents, x, y, 1);
}

static int HostStartAvailableVillageEvent(s8 x, s8 y)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    EXPECT(grp != NULL);
    return HostDispatchEventList(grp->locationBasedEvents, x, y, 3);
}

static void HostRunWaitEvents(void)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    EXPECT(grp != NULL);

    if (GradoCh04_IsEvacuationComplete())
    {
        SetFlag(EVFLAG_WIN);
        CallEndEvent();
        return;
    }

    if (AreAnyEnemyUnitDead() == 0)
        SetFlag(EVFLAG_DEFEAT_ALL);
    else
        ClearFlag(EVFLAG_DEFEAT_ALL);

    if (CheckFlag(EVFLAG_GAMEOVER) || CountAvailableBlueUnits() == 0)
    {
        ForceGameOver();
        return;
    }

    HostDispatchEventList(grp->miscBasedEvents, 0, 0, 0);
}

static void HostRunPhaseSwitchEvents(void)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    u8 ch = gPlaySt.chapterIndex;
    EXPECT(grp != NULL);

    if (ch != 0)
    {
        int type = GetROMChapterStruct(ch)->goalWindowDataType;
        if ((type == GOAL_TYPE_DEFEAT_ALL || type == GOAL_TYPE_DEFEAT_BOSS) && AreAnyEnemyUnitDead() == 0)
        {
            SetFlag(EVFLAG_WIN);
            CallEndEvent();
            return;
        }
    }

    HostDispatchEventList(grp->turnBasedEvents, 0, 0, 0);
}

/* =========================================================================
 * Production Event-Trigger Dispatchers & Unmet-Condition Negative Controls
 * ========================================================================= */
static void BeginTrace(struct ExecTrace * tr)
{
    memset(tr, 0, sizeof(*tr));
    tr->mnc2Target = -1;
    sMnc2Fired = 0;
    sLastMnc2Chapter = -1;
    sMnc4Reached = 0;
    sActiveTrace = tr;
    sAutoExecCalledEvent = 1;
}

static void EndTrace(void)
{
    sAutoExecCalledEvent = 0;
    sActiveTrace = NULL;
}

static void DefeatEnemyByPid(u8 pid)
{
    int i;
    int found = 0;

    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD) && u->pCharacterData->number == pid)
        {
            u->curHP = 0;
            u->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
            DisplayDefeatTalkForPid(pid);
            found++;
        }
    }
    EXPECT(found > 0);
}

static void DefeatAllEnemies(void)
{
    int i;
    int defeated = 0;

    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD))
        {
            u8 pid = u->pCharacterData->number;
            u->curHP = 0;
            u->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
            DisplayDefeatTalkForPid(pid);
            defeated++;
        }
    }
    EXPECT(defeated > 0);
}

static void VerifyWaitDoesNotClear(u8 currentCh)
{
    struct ExecTrace negTr;
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);

    EXPECT(amelia != NULL);
    if (gActiveUnit == NULL)
        gActiveUnit = amelia;
    BeginTrace(&negTr);
    HostRunWaitEvents();
    EndTrace();
    EXPECT(sMnc2Fired == 0);
    EXPECT(sMnc4Reached == 0);
    EXPECT(gPlaySt.chapterIndex == currentCh);
    sTriggerNegControlsPassed++;
}

static void VerifyPhaseSwitchDoesNotClear(u8 currentCh, u16 turnNumber, u8 faction)
{
    struct ExecTrace negTr;

    gPlaySt.chapterTurnNumber = turnNumber;
    gPlaySt.faction = faction;
    BeginTrace(&negTr);
    HostRunPhaseSwitchEvents();
    EndTrace();
    EXPECT(sMnc2Fired == 0);
    EXPECT(sMnc4Reached == 0);
    EXPECT(gPlaySt.chapterIndex == currentCh);
    sTriggerNegControlsPassed++;
}

static void VerifySeizeTileDoesNotClear(u8 currentCh, s8 x, s8 y)
{
    struct ExecTrace negTr;
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);

    EXPECT(amelia != NULL);
    amelia->xPos = x;
    amelia->yPos = y;
    gActiveUnit = amelia;
    BeginTrace(&negTr);
    HostStartAvailableSeizeEvent(x, y);
    MaybeCallEndEvent();
    EndTrace();
    EXPECT(sMnc2Fired == 0);
    EXPECT(sMnc4Reached == 0);
    EXPECT(gPlaySt.chapterIndex == currentCh);
    sTriggerNegControlsPassed++;
}

static void TriggerDefeatBossClear(u8 bossPid, struct ExecTrace * tr)
{
    u8 curCh = gPlaySt.chapterIndex;
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);

    EXPECT(amelia != NULL);
    gActiveUnit = amelia;
    VerifyWaitDoesNotClear(curCh);
    DefeatEnemyByPid(bossPid);
    EXPECT(CheckFlag(EVFLAG_DEFEAT_BOSS) == 1);
    BeginTrace(tr);
    HostRunWaitEvents();
    EndTrace();
    sProductionTriggerClears++;
}

static void TriggerDefeatAllClear(struct ExecTrace * tr)
{
    u8 curCh = gPlaySt.chapterIndex;
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);

    EXPECT(amelia != NULL);
    gActiveUnit = amelia;
    VerifyWaitDoesNotClear(curCh);
    DefeatAllEnemies();
    EXPECT(AreAnyEnemyUnitDead() == 0);
    BeginTrace(tr);
    HostRunWaitEvents();
    EndTrace();
    sProductionTriggerClears++;
}

static void TriggerSeizeClear(s8 seizeX, s8 seizeY, struct ExecTrace * tr)
{
    u8 curCh = gPlaySt.chapterIndex;
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);

    EXPECT(amelia != NULL);
    EXPECT(HostGetAvailableTileEventCommand(0, 0) != TILE_COMMAND_SEIZE);
    VerifySeizeTileDoesNotClear(curCh, 0, 0);

    amelia->xPos = seizeX;
    amelia->yPos = seizeY;
    gActiveUnit = amelia;
    EXPECT(CanUnitSeize(amelia) == TRUE);
    EXPECT(HostGetAvailableTileEventCommand(seizeX, seizeY) == TILE_COMMAND_SEIZE);
    BeginTrace(tr);
    HostStartAvailableSeizeEvent(seizeX, seizeY);
    EXPECT(CheckFlag(EVFLAG_WIN) == 1);
    MaybeCallEndEvent();
    EndTrace();
    sProductionTriggerClears++;
}

static void TriggerTurnSurvivalClear(u16 clearTurn, struct ExecTrace * tr)
{
    u8 curCh = gPlaySt.chapterIndex;

    EXPECT(AreAnyEnemyUnitDead() != 0);
    VerifyPhaseSwitchDoesNotClear(curCh, (u16)(clearTurn - 1), FACTION_BLUE);

    gPlaySt.chapterTurnNumber = clearTurn;
    gPlaySt.faction = FACTION_BLUE;
    BeginTrace(tr);
    HostRunPhaseSwitchEvents();
    EndTrace();
    sProductionTriggerClears++;
}

static void EvacuateCh04CivilianViaArea(u8 civPid)
{
    struct Unit * civ = GetUnitFromCharIdAndFaction(civPid, FACTION_GREEN);
    struct ExecTrace sub;

    EXPECT(civ != NULL);
    civ->xPos = 0;
    civ->yPos = 4;
    gActiveUnit = civ;
    BeginTrace(&sub);
    HostRunWaitEvents();
    EndTrace();
    EXPECT(sMnc2Fired == 0);
    EXPECT(gPlaySt.chapterIndex == CHAPTER_L_4);
}

static void TriggerCh04EscapeClear(struct ExecTrace * tr)
{
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    int i;

    EXPECT(amelia != NULL);
    amelia->xPos = 2;
    amelia->yPos = 4;
    gActiveUnit = amelia;
    VerifyWaitDoesNotClear(CHAPTER_L_4);

    for (i = 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u) || (u->state & (US_DEAD | US_NOT_DEPLOYED | US_BIT16)) != 0)
            continue;
        if (u->pCharacterData->number == GRADO_CHAR_AMELIA)
            continue;
        u->xPos = 0;
        u->yPos = 4;
        gActiveUnit = u;
        {
            struct ExecTrace sub;
            BeginTrace(&sub);
            HostRunWaitEvents();
            EndTrace();
        }
        EXPECT(sMnc2Fired == 0);
        EXPECT(gPlaySt.chapterIndex == CHAPTER_L_4);
    }

    amelia->xPos = 0;
    amelia->yPos = 4;
    gActiveUnit = amelia;
    BeginTrace(tr);
    HostRunWaitEvents();
    EndTrace();
    sProductionTriggerClears++;
}

static void TriggerCh16WestEscapeClear(struct ExecTrace * tr)
{
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);

    EXPECT(amelia != NULL);
    amelia->xPos = 10;
    amelia->yPos = 8;
    gActiveUnit = amelia;
    VerifyWaitDoesNotClear(GRADO_CHAPTER_CH16);

    amelia->xPos = 1;
    amelia->yPos = 8;
    gActiveUnit = amelia;
    BeginTrace(tr);
    HostRunWaitEvents();
    EndTrace();
    sProductionTriggerClears++;
}

static void TriggerCh17PhantomsClear(struct ExecTrace * tr)
{
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);

    EXPECT(amelia != NULL);
    gActiveUnit = amelia;
    DefeatEnemyByPid(GRADO_CHAR_PHANTOM_VALTER);
    DefeatEnemyByPid(GRADO_CHAR_PHANTOM_SELENA);
    DefeatEnemyByPid(GRADO_CHAR_PHANTOM_CAELLACH);
    DefeatEnemyByPid(GRADO_CHAR_PHANTOM_RIEV);
    /* Negative control: 4 of 5 phantoms defeated must NOT fire ending or MNC2! */
    VerifyWaitDoesNotClear(GRADO_CHAPTER_CH17);

    DefeatEnemyByPid(GRADO_CHAR_PHANTOM_GLEN);
    EXPECT(AreAnyEnemyUnitDead() != 0); /* Non-phantom foe still alive -> phantom AFEV, not rout */
    BeginTrace(tr);
    HostRunWaitEvents();
    EndTrace();
    sProductionTriggerClears++;
}

static void TriggerCh18xMemoriesClear(struct ExecTrace * tr)
{
    static const s8 kMemCoords[5][2] = {
        { 12, 2 }, { 4, 3 }, { 19, 3 }, { 4, 13 }, { 19, 13 },
    };
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    int i;

    EXPECT(amelia != NULL);
    amelia->xPos = 9;
    amelia->yPos = 6;
    gActiveUnit = amelia;
    VerifyWaitDoesNotClear(GRADO_CHAPTER_CH18X);

    for (i = 0; i < 4; i++)
    {
        struct ExecTrace sub;
        amelia->xPos = kMemCoords[i][0];
        amelia->yPos = kMemCoords[i][1];
        gActiveUnit = amelia;
        BeginTrace(&sub);
        HostRunWaitEvents();
        EndTrace();
        EXPECT(sMnc2Fired == 0);
        EXPECT(gPlaySt.chapterIndex == GRADO_CHAPTER_CH18X);
        sTriggerNegControlsPassed++;
    }

    amelia->xPos = kMemCoords[4][0];
    amelia->yPos = kMemCoords[4][1];
    gActiveUnit = amelia;
    BeginTrace(tr);
    HostRunWaitEvents();
    EndTrace();
    sProductionTriggerClears++;
}

/* Verify chapter metadata, GetChapterTitleWM (Defect #1), GradoChapterTitle_RenderToBuffer,
 * GetBattleMapKind, and every scripted chest/village MapChange (Defect #2) for `ch`. */
static int VerifyChapterSurface(u8 ch, const char * expectInternalName,
                                const int chests[][2], int chestCount,
                                const int villages[][2], int villageCount,
                                int * outTitleWmId)
{
    const struct ROMChapterData * cd = GetROMChapterStruct(ch);
    u32 titleBuf[32 * 2 * 8];
    int i, nonzero = 0, wmId;

    EXPECT(cd != NULL);
    EXPECT(cd->internalName != NULL);
    EXPECT(strcmp(cd->internalName, expectInternalName) == 0);
    EXPECT(cd->mapEventDataId != 0);
    EXPECT(cd->chapTitleId == ch);
    EXPECT(GetChapterEventDataPointer(ch) != NULL);
    EXPECT(GetBattleMapKind() == BATTLEMAP_KIND_STORY);

    wmId = GetChapterTitleWM(&gPlaySt);
    EXPECT(wmId == (int)ch);
    if (outTitleWmId != NULL)
        *outTitleWmId = wmId;

    memset(titleBuf, 0, sizeof(titleBuf));
    EXPECT(GradoChapterTitle_RenderToBuffer(titleBuf, ch) == TRUE);
    for (i = 0; i < 32 * 2 * 8; i++)
        if (titleBuf[i] != 0) nonzero++;
    EXPECT(nonzero > 0);

    for (i = 0; i < chestCount; i++)
    {
        int cid = GetMapChangeIdAt(chests[i][0], chests[i][1]);
        const struct MapChange * mc = GetMapChange(cid);
        u16 fullChest = GetChapterClosedChestTile(ch);
        EXPECT(cid >= 0 && mc != NULL && mc->data != NULL);
        EXPECT(ApplyAndValidateTileMapChange(mc, fullChest, (s8)chests[i][0], (s8)chests[i][1], TERRAIN_CHEST_EMPTY) == 1);
    }
    for (i = 0; i < villageCount; i++)
    {
        int cid = GetMapChangeIdAt(villages[i][0], villages[i][1]);
        const struct MapChange * mc = GetMapChange(cid);
        u16 openTile = LookupChapterMarVillageBaseTile(ch, (s8)villages[i][0], (s8)villages[i][1]);
        EXPECT(ResolveChapterTileTerrain(ch, openTile) == GetChapterVisitOpenTerrain(ch));
        EXPECT(HostGetAvailableTileEventCommand((s8)villages[i][0], (s8)villages[i][1]) == TILE_COMMAND_VISIT);
        EXPECT(cid >= 0 && mc != NULL && mc->data != NULL);
        EXPECT(ApplyAndValidateTileMapChange(mc, openTile, (s8)villages[i][0], (s8)villages[i][1], GetChapterVisitClosedTerrain(ch)) == 1);
    }
    return 1;
}

/* Negative controls proving ApplyAndValidateTileMapChange rejects broken village MapChanges:
 * NULL data pointer, unchanged/open-village tile (0x0DA0), no-op zero tile (0x0000), and
 * wrong terrain tiles (empty chest 0x0004, cliff 0x0050) — while accepting valid 0x0080. */
static void VerifyVillageClosureNegativeControls(void)
{
    static const u16 kOpenVillageTile[1] = { 0x0DA0u };
    static const u16 kZeroTile[1]        = { 0x0000u };
    static const u16 kWrongChestTile[1]  = { 0x0004u };
    static const u16 kWrongCliffTile[1]  = { 0x0050u };
    static const u16 kValidClosedTile[1] = { 0x0080u };

    const struct MapChange mcNull      = { .id = 0, .xOrigin = 5, .yOrigin = 4, .xSize = 1, .ySize = 1, .data = NULL };
    const struct MapChange mcUnchanged = { .id = 0, .xOrigin = 5, .yOrigin = 4, .xSize = 1, .ySize = 1, .data = kOpenVillageTile };
    const struct MapChange mcZero      = { .id = 0, .xOrigin = 5, .yOrigin = 4, .xSize = 1, .ySize = 1, .data = kZeroTile };
    const struct MapChange mcChest     = { .id = 0, .xOrigin = 5, .yOrigin = 4, .xSize = 1, .ySize = 1, .data = kWrongChestTile };
    const struct MapChange mcCliff     = { .id = 0, .xOrigin = 5, .yOrigin = 4, .xSize = 1, .ySize = 1, .data = kWrongCliffTile };
    const struct MapChange mcValid     = { .id = 0, .xOrigin = 5, .yOrigin = 4, .xSize = 1, .ySize = 1, .data = kValidClosedTile };
    u8 savedCh = gPlaySt.chapterIndex;
    gPlaySt.chapterIndex = CHAPTER_L_1;

    EXPECT(ApplyAndValidateTileMapChange(&mcNull,      0x0DA0u, 5, 4, TERRAIN_VILLAGE_CLOSED) == 0);
    sVillageClosureNegControlsPassed++;
    EXPECT(ApplyAndValidateTileMapChange(&mcUnchanged, 0x0DA0u, 5, 4, TERRAIN_VILLAGE_CLOSED) == 0);
    sVillageClosureNegControlsPassed++;
    EXPECT(ApplyAndValidateTileMapChange(&mcZero,      0x0DA0u, 5, 4, TERRAIN_VILLAGE_CLOSED) == 0);
    sVillageClosureNegControlsPassed++;
    EXPECT(ApplyAndValidateTileMapChange(&mcChest,     0x0DA0u, 5, 4, TERRAIN_VILLAGE_CLOSED) == 0);
    sVillageClosureNegControlsPassed++;
    EXPECT(ApplyAndValidateTileMapChange(&mcCliff,     0x0DA0u, 5, 4, TERRAIN_VILLAGE_CLOSED) == 0);
    sVillageClosureNegControlsPassed++;
    EXPECT(ApplyAndValidateTileMapChange(&mcValid,     0x0DA0u, 5, 4, TERRAIN_VILLAGE_CLOSED) == 1);
    gPlaySt.chapterIndex = savedCh;
}

/* Dispatch a real registered village/indoor-office event and assert the base tile changes from
 * the chapter's decoded .mar open tile to its chapter-TileConfiguration closed tile. */
static void VisitRegisteredVillageReal(s8 x, s8 y)
{
    u8 ch = gPlaySt.chapterIndex;
    u16 openTile = LookupChapterMarVillageBaseTile(ch, x, y);
    int beforeChanges = sTileChangeCallCount;

    EXPECT(gActiveUnit != NULL && gActiveUnit->pCharacterData != NULL);
    EXPECT(HostGetAvailableTileEventCommand(x, y) == TILE_COMMAND_VISIT);
    sTestBmMapBaseTileRows[y][x] = openTile;
    sTestBmMapTerrainRows[y][x] = ResolveChapterTileTerrain(ch, openTile);
    EXPECT(sTestBmMapTerrainRows[y][x] == GetChapterVisitOpenTerrain(ch));

    sAutoExecCalledEvent = 1;
    if (ch == CHAPTER_L_1 || ch == CHAPTER_L_4)
        StartAvailableTileEvent(x, y);
    else
        EXPECT(HostStartAvailableVillageEvent(x, y) == 1);
    sAutoExecCalledEvent = 0;

    EXPECT(sTileChangeCallCount == beforeChanges + 1);
    EXPECT(sTestBmMapBaseTileRows[y][x] != 0);
    EXPECT(sTestBmMapBaseTileRows[y][x] != openTile);
    EXPECT(sTestBmMapTerrainRows[y][x] == GetChapterVisitClosedTerrain(ch));
    sPathAVillagesClosedViaEvent++;
}

/* Dispatch a real scripted chest via StartAvailableChestTileEvent -> grado_chest_dispatch.c ->
 * bmtrick.c:GetMapChangeIdAt -> CallTileChangeEvent -> CallEvent -> EventScr! */
static void OpenScriptedChestReal(s8 x, s8 y)
{
    u8 ch = gPlaySt.chapterIndex;
    u16 fullChest = GetChapterClosedChestTile(ch);
    int beforeChanges = sTileChangeCallCount;
    sTestBmMapTerrainRows[y][x] = TERRAIN_CHEST_FULL;
    sTestBmMapBaseTileRows[y][x] = fullChest;
    sAutoExecCalledEvent = 1;
    if (ch == CHAPTER_L_4)
        StartAvailableTileEvent(x, y);
    else
        StartAvailableChestTileEvent(x, y);
    sAutoExecCalledEvent = 0;
    EXPECT(sTileChangeCallCount == beforeChanges + 1);
    EXPECT(sTestBmMapBaseTileRows[y][x] != fullChest);
    EXPECT(sTestBmMapTerrainRows[y][x] == TERRAIN_CHEST_EMPTY);
}

static void RaiseSupportToA(u8 pidA, u8 pidB)
{
    struct Unit * a = GetUnitFromCharId(pidA);
    struct Unit * b = GetUnitFromCharId(pidB);
    int idxA, idxB, r;
    EXPECT(a != NULL && b != NULL);
    idxA = GetUnitSupporterNum(a, pidB);
    idxB = GetUnitSupporterNum(b, pidA);
    EXPECT(idxA >= 0 && idxB >= 0);
    for (r = 0; r < 3; r++)
    {
        a->supports[idxA] = (u8)(r == 0 ? SUPPORT_EXP_C : (r == 1 ? SUPPORT_EXP_B : SUPPORT_EXP_A));
        b->supports[idxB] = a->supports[idxA];
        UnitGainSupportLevel(a, idxA);
        UnitGainSupportLevel(b, idxB);
    }
    EXPECT(GetUnitSupportLevel(a, idxA) == SUPPORT_LEVEL_A);
    EXPECT(GetUnitSupportLevel(b, idxB) == SUPPORT_LEVEL_A);
}

static void SimulateCoreRetreat(u8 pid)
{
    struct ExecTrace defeatTr;
    struct Unit * u = GetUnitFromCharId(pid);
    EXPECT(u != NULL);
    BeginTrace(&defeatTr);
    DisplayDefeatTalkForPid(pid);
    EndTrace();
    u->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    EXPECT(defeatTr.gameOverHit == 0);
    EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
    EXPECT(sGameOverEventCalled == 0);
}

static void SimulateOrdinaryPermadeath(u8 pid, u8 deathCh)
{
    struct ExecTrace defeatTr;
    struct Unit * u = GetUnitFromCharId(pid);
    struct UnitUsageStats * bwl;
    EXPECT(u != NULL);
    EXPECT(gPlaySt.chapterIndex == deathCh);
    EXPECT(GetPidDefeatType(pid) == DEFEAT_DIED);
    EXPECT(CheckBattleDefeatTalk(pid) == 1);
    BeginTrace(&defeatTr);
    DisplayDefeatTalkForPid(pid);
    EndTrace();
    EXPECT(defeatTr.textCount >= 1);
    EXPECT(defeatTr.textShown[0] != 0);
    u->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    PidStatsRecordDefeatInfo(pid, 0, DEFEAT_CAUSE_COMBAT);
    bwl = GetPidStats(pid);
    EXPECT(bwl != NULL);
    EXPECT(bwl->deathLoc == deathCh);
    EXPECT(bwl->deathSkirm == 0);
    EXPECT(defeatTr.gameOverHit == 0);
    EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
    EXPECT(sGameOverEventCalled == 0);
}

/* =========================================================================
 * Per-Chapter Alpha Result Matrix (22 rows)
 * ========================================================================= */
struct ChapterAlphaReport
{
    const char * name;
    int chapterIndex;
    const char * internalName;
    int mainPass;
    int retreatPass;
    int statePass;
    int mnc2Next;
    u32 goldAfter;
    int blueRosterCount;
    int saveLoadValid;
    int titleWmId;
    int mapChangesValid;
};

static struct ChapterAlphaReport sChReports[22];

static const u8 kPlayable26[26] = {
    GRADO_CHAR_AMELIA, GRADO_CHAR_DUESSEL, GRADO_CHAR_NATASHA, GRADO_CHAR_KNOLL, GRADO_CHAR_CORMAG,
    GRADO_CHAR_ODO, GRADO_CHAR_PERRIN, GRADO_CHAR_REVA, GRADO_CHAR_REIN, GRADO_CHAR_ELNA,
    GRADO_CHAR_FALK, GRADO_CHAR_VERA, GRADO_CHAR_HALRIC,
    GRADO_CHAR_VANESSA, GRADO_CHAR_FRANZ, GRADO_CHAR_NEIMI, GRADO_CHAR_COLM,
    GRADO_CHAR_GERIK, GRADO_CHAR_TETHYS, GRADO_CHAR_MARISA, GRADO_CHAR_ARTUR,
    GRADO_CHAR_SALEH, GRADO_CHAR_EWAN, GRADO_CHAR_TANA, GRADO_CHAR_LARACHEL, GRADO_CHAR_DOZLA,
};

static int RunCharacterEndingsAudit(int * outPairedCount, int * outSoloCount, int * outDeadEpitaphCount)
{
    struct CharacterEndingProc proc;
    struct EndingBattleTextProc textProc;
    int paired = 0, solo = 0, deadEp = 0;
    u8 seen[256];
    int safety = 0;

    memset(&proc, 0, sizeof(proc));
    memset(seen, 0, sizeof(seen));
    proc.pCharacterEnding = gCharacterEndingsByRoute[0];
    proc.pCharacterEndingBkp = gCharacterEndingsByRoute[0];

    for (;;)
    {
        EXPECT(safety++ < 128);
        sLastProcGotoLabel = -1;
        LoadNextCharacterEnding(&proc);
        if (sLastProcGotoLabel == 100)
            break;
        EXPECT(proc.pCharacterEnding != NULL);
        memset(&textProc, 0, sizeof(textProc));
        textProc.pCharacterEnding = proc.pCharacterEnding;
        textProc.unitA = proc.unitA;
        textProc.unitB = proc.unitB;
        EndingBattleInitText(&textProc);
        EXPECT(textProc.str != NULL && textProc.str[0] != '\0');

        if (proc.pCharacterEnding->type == CHARACTER_ENDING_PAIRED)
        {
            EXPECT(proc.unitA != NULL && proc.unitB != NULL);
            EXPECT(seen[proc.pCharacterEnding->pidA] == 0);
            EXPECT(seen[proc.pCharacterEnding->pidB] == 0);
            seen[proc.pCharacterEnding->pidA] = 1;
            seen[proc.pCharacterEnding->pidB] = 1;
            paired++;
        }
        else if (proc.pCharacterEnding->type == CHARACTER_ENDING_SOLO)
        {
            int pid = proc.pCharacterEnding->pidA;
            EXPECT(proc.unitA != NULL);
            EXPECT(seen[pid] == 0);
            seen[pid] = 1;
            solo++;
            if ((proc.unitA->state & US_DEAD) != 0 && GetPidDefeatType(pid) == DEFEAT_DIED)
            {
                int epId = GradoEnding_GetPermadeathEpitaphTextId(pid);
                if (epId != 0)
                {
                    char expectedEp[512];
                    DecodeMsgDataHuffmanInto(epId, expectedEp, sizeof(expectedEp));
                    if (strstr(textProc.str, expectedEp) != NULL)
                        deadEp++;
                }
            }
        }
    }

    if (outPairedCount) *outPairedCount = paired;
    if (outSoloCount) *outSoloCount = solo;
    if (outDeadEpitaphCount) *outDeadEpitaphCount = deadEp;
    return paired * 2 + solo;
}

/* =========================================================================
 * PATH A: Single Continuous 22-Chapter Main + Optional (CH-05X + CH-18X)
 *         Playthrough with Real Unit Carryover, Real SRAM Save/Reload,
 *         All 26 Playable Recruits, All 9 Choices, All 7 Shops, All 17
 *         Scripted Chests, Support C->B->A, MNC4, and CharacterEndings!
 * ========================================================================= */
static u32 sPathACh18Gold = 0;
static u32 sPathAFinalGold = 0;
static int sPathARosterRecruited = 0;
static int sPathAPairedCards = 0;
static int sPathASoloCards = 0;
static int sPathAShopsVerified = 0;
static int sPathAChestsVerified = 0;
static int sPathAEndingOverlays = 0;

static void RunPathA_Full22Chapters(void)
{
    struct ExecTrace tr;
    struct Unit * amelia;
    u16 val = 0;
    int i;

    ResetCampaignStart();
    VerifyVillageClosureNegativeControls();

    /* --- CH-00 (idx 0) --- */
    {
        int wmId = 0;
        gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
        VerifyChapterSurface(CHAPTER_L_PROLOGUE, "GRADO_CH00", NULL, 0, NULL, 0, &wmId);
        GradoCh00_InitOpeningState();
        EXPECT(gPlaySt.partyGoldAmount == 1500u);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_AMELIA) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_DUESSEL) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_NATASHA) != NULL);
        EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_AMELIA));
        EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_DUESSEL));
        EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_NATASHA));
        TriggerDefeatBossClear(GRADO_CHAR_BOSS_CH00_RAIDER, &tr);
        EXPECT(tr.mnc2Target == CHAPTER_L_1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH00_CLEAR, CHAPTER_L_PROLOGUE, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(SaveAndReloadBetweenChapters(CHAPTER_L_1));
        sChReports[0] = (struct ChapterAlphaReport){ "CH-00", 0, "GRADO_CH00", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-01 (idx 1) --- */
    {
        const int v1[2][2] = { {5,4}, {11,7} };
        int wmId = 0;
        VerifyChapterSurface(CHAPTER_L_1, "GRADO_CH01", NULL, 0, v1, 2, &wmId);
        GradoCh01_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        gActiveUnit = amelia;
        VisitRegisteredVillageReal(5, 4);
        VisitRegisteredVillageReal(11, 7); /* Recruits Reva & closes village via StartAvailableTileEvent! */
        EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) != NULL);
        TriggerDefeatAllClear(&tr);
        EXPECT(tr.mnc2Target == CHAPTER_L_2);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH01_CLEAR, CHAPTER_L_1, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(SaveAndReloadBetweenChapters(CHAPTER_L_2));
        sChReports[1] = (struct ChapterAlphaReport){ "CH-01", 1, "GRADO_CH01", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-02 (idx 2): Choice 1 Legitimacy + Armory #1 + East Vault Chest (14,5) + Odo/Perrin/Knoll --- */
    {
        const int c2[1][2] = { {14,5} };
        int wmId = 0;
        VerifyChapterSurface(CHAPTER_L_2, "GRADO_CH02", c2, 1, NULL, 0, &wmId);
        GradoCh02_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        gActiveUnit = amelia;
        OpenScriptedChestReal(14, 5);
        sPathAChestsVerified++;
        /* Shop #1 negative control before unlock (MENU_DISABLED with help) -> then unlock via COUNCIL T4 */
        sForcedTileCmd = TILE_COMMAND_ARMORY;
        EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_DISABLED);
        GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_COUNCIL);
        GradoCh02_TryOpenShopForTurn(4);
        EXPECT(GradoCh02_IsShopOpen() == TRUE);
        EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
        sForcedTileCmd = 0;
        sPathAShopsVerified++;
        GradoCh02_GrantCivicFunds();
        GradoCh02_RecruitOdo();
        GradoCh02_RecruitPerrin();
        EXPECT(CanUnitSeize(amelia) == TRUE);
        EXPECT(CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_DUESSEL)) == TRUE);
        TriggerSeizeClear(14, 1, &tr);
        EXPECT(tr.mnc2Target == CHAPTER_L_3);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_KNOLL) != NULL);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_LEGITIMACY_COUNCIL);
        EXPECT(SaveAndReloadBetweenChapters(CHAPTER_L_3));
        sChReports[2] = (struct ChapterAlphaReport){ "CH-02", 2, "GRADO_CH02", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-03 (idx 3): Cormag auto-join --- */
    {
        int wmId = 0;
        VerifyChapterSurface(CHAPTER_L_3, "GRADO_CH03", NULL, 0, NULL, 0, &wmId);
        GradoCh03_InitOpeningState();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_CORMAG) != NULL);
        EXPECT(IsCharacterForceDeployed_(GRADO_CHAR_CORMAG));
        GradoCh03_WithdrawBaldric();
        TriggerDefeatAllClear(&tr);
        EXPECT(tr.mnc2Target == CHAPTER_L_4);
        EXPECT(gPlaySt.partyGoldAmount == 6500u);
        EXPECT(SaveAndReloadBetweenChapters(CHAPTER_L_4));
        sChReports[3] = (struct ChapterAlphaReport){ "CH-03", 3, "GRADO_CH03", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-04 (idx 4): Rein recruit + Chest + Village + AREA Evacuation --- */
    {
        const int c4[1][2] = { {14,3} };
        const int v4[1][2] = { {9,5} };
        int wmId = 0;
        VerifyChapterSurface(CHAPTER_L_4, "GRADO_CH04", c4, 1, v4, 1, &wmId);
        GradoCh04_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        gActiveUnit = amelia;
        GradoCh04_RecruitRein();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_REIN) != NULL);
        VisitRegisteredVillageReal(9, 5);
        GradoCh04_VisitHouse();
        OpenScriptedChestReal(14, 3);
        sPathAChestsVerified++;
        EvacuateCh04CivilianViaArea(GRADO_CHAR_CH04_CIV_01);
        EvacuateCh04CivilianViaArea(GRADO_CHAR_CH04_CIV_02);
        EvacuateCh04CivilianViaArea(GRADO_CHAR_CH04_CIV_03);
        TriggerCh04EscapeClear(&tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH05);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH05));
        sChReports[4] = (struct ChapterAlphaReport){ "CH-04", 4, "GRADO_CH04", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-05 (idx 5): Vera recruit + 3 Chests (Lyon's Box unlocks CH-05X!) --- */
    {
        const int c5[3][2] = { {8,2}, {13,1}, {13,10} };
        const int v5[1][2] = { {3,2} };
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH05, "GRADO_CH05", c5, 3, v5, 1, &wmId);
        GradoCh05_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        gActiveUnit = amelia;
        GradoCh05_RecruitVera();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_VERA) != NULL);
        VisitRegisteredVillageReal(3, 2);
        OpenScriptedChestReal(8, 2);   /* Lyon Box -> unlocks CH-05X! */
        OpenScriptedChestReal(13, 1);  /* Elfire */
        OpenScriptedChestReal(13, 10); /* +1,500G */
        sPathAChestsVerified += 3;
        EXPECT(GradoCh05_IsCh05xUnlocked() == 1);
        TriggerSeizeClear(15, 5, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH05X);
        EXPECT(gPlaySt.partyGoldAmount == 11000u);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH05X));
        sChReports[5] = (struct ChapterAlphaReport){ "CH-05", 5, "GRADO_CH05", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-05X (idx 6): Optional Gaiden --- */
    {
        const int c5x[2][2] = { {3,2}, {10,9} };
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH05X, "GRADO_CH05X", c5x, 2, NULL, 0, &wmId);
        GradoCh05x_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        OpenScriptedChestReal(3, 2);
        GradoCh05x_ReadLetterB();
        GradoCh05x_ReadFinalLetter();
        OpenScriptedChestReal(10, 9);
        sPathAChestsVerified += 2;
        TriggerDefeatAllClear(&tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH06);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH05X_CLEAR, GRADO_CHAPTER_CH05X, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH06));
        sChReports[6] = (struct ChapterAlphaReport){ "CH-05X", 6, "GRADO_CH05X", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-06 (idx 7): Franz/Vanessa/Neimi/Colm join + Shop #2 + Choice 2 Renais --- */
    {
        const int v6[2][2] = { {5,2}, {16,14} };
        const int menuRenais[2] = { 1, 0 }; /* LIMITED, Confirm Yes */
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH06, "GRADO_CH06", NULL, 0, v6, 2, &wmId);
        GradoCh06_InitOpeningState();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_FRANZ) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_VANESSA) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_NEIMI) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_COLM) != NULL);
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        sForcedTileCmd = TILE_COMMAND_VENDOR;
        EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
        sForcedTileCmd = 0;
        sPathAShopsVerified++;
        VisitRegisteredVillageReal(5, 2);
        VisitRegisteredVillageReal(16, 14);
        QueueMenus(menuRenais, 2);
        TriggerSeizeClear(22, 8, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH07);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RENAIS_LIMITED);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH07));
        sChReports[7] = (struct ChapterAlphaReport){ "CH-06", 7, "GRADO_CH06", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-07 (idx 8): Conditional Falk recruitment by ACTIVE Cormag! --- */
    {
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH07, "GRADO_CH07", NULL, 0, NULL, 0, &wmId);
        GradoCh07_InitOpeningState();
        /* Non-Cormag cannot recruit Falk (negative control), then active Cormag DOES! */
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(GradoCh07_TryRecruitFalk() == 0);
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_CORMAG);
        EXPECT(GradoCh07_TalkOranByCormag() >= 2);
        EXPECT(GradoCh07_TryRecruitFalk() == 1);
        EXPECT(GetUnitFromCharIdAndFaction(GRADO_CHAR_FALK, FACTION_BLUE) != NULL);
        TriggerDefeatBossClear(GRADO_CHAR_BOSS_CH07_DELVIN, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH08);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH08));
        sChReports[8] = (struct ChapterAlphaReport){ "CH-07", 8, "GRADO_CH07", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-08 (idx 9): Gerik/Marisa/Tethys/Halric + Shop #3 + Desert Customs Side-House + Choice 3 Saltroad --- */
    {
        const int v8[1][2] = { {10,12} };
        const int menuSalt[2] = { 1, 0 }; /* CONCEDE, Confirm Yes */
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH08, "GRADO_CH08", NULL, 0, v8, 1, &wmId);
        GradoCh08_InitOpeningState();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_GERIK) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_MARISA) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_TETHYS) != NULL);
        GradoCh08_RecruitHalric();
        EXPECT(GetUnitFromCharIdAndFaction(GRADO_CHAR_HALRIC, FACTION_BLUE) != NULL);
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        sForcedTileCmd = TILE_COMMAND_ARMORY;
        EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
        sForcedTileCmd = 0;
        sPathAShopsVerified++;
        VisitRegisteredVillageReal(10, 12);
        GradoCh08_OpenChest(); /* Desert Customs Side-House (18,5) */
        QueueMenus(menuSalt, 2);
        TriggerSeizeClear(15, 6, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH09);
        EXPECT(gPlaySt.partyGoldAmount == 19800u);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH09));
        sChReports[9] = (struct ChapterAlphaReport){ "CH-08", 9, "GRADO_CH08", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-09 (idx 10): Elna + Artur + Shop #4 (Relief Station Visit unlock) + TURN(8) survival --- */
    {
        const int v9[1][2] = { {2,3} };
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH09, "GRADO_CH09", NULL, 0, v9, 1, &wmId);
        GradoCh09_InitOpeningState();
        GradoCh09_RecruitElna();
        GradoCh09_RecruitArtur();
        EXPECT(GetUnitFromCharIdAndFaction(GRADO_CHAR_ELNA, FACTION_BLUE) != NULL);
        EXPECT(GetUnitFromCharIdAndFaction(GRADO_CHAR_ARTUR, FACTION_BLUE) != NULL);
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        sForcedTileCmd = TILE_COMMAND_VENDOR;
        amelia->xPos = 19; amelia->yPos = 3;
        EXPECT(VendorCommandUsability(NULL, 0) == MENU_DISABLED);
        GradoCh09_VisitReliefStation();
        EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
        sForcedTileCmd = 0;
        sPathAShopsVerified++;
        VisitRegisteredVillageReal(2, 3);
        GradoCh09_RetakeDepot();
        TriggerTurnSurvivalClear(8, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH10);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val != 0);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH10));
        sChReports[10] = (struct ChapterAlphaReport){ "CH-09", 10, "GRADO_CH09", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-10 (idx 11): 2 Chests + Choice 4 Truth + TURN(10) survival --- */
    {
        const int c10[2][2] = { {2,1}, {16,1} };
        const int menuTruth[2] = { 1, 0 }; /* LIMITED, Confirm Yes */
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH10, "GRADO_CH10", c10, 2, NULL, 0, &wmId);
        GradoCh10_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        OpenScriptedChestReal(2, 1);
        OpenScriptedChestReal(16, 1);
        sPathAChestsVerified += 2;
        QueueMenus(menuTruth, 2);
        TriggerTurnSurvivalClear(10, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH11);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_TRUTH_LIMITED);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH11));
        sChReports[11] = (struct ChapterAlphaReport){ "CH-10", 11, "GRADO_CH10", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-11 (idx 12): Grain delivery AREA + Seize_(18,6) + Choice 5 Ration --- */
    {
        const int menuRation[2] = { 2, 0 }; /* EVEN, Confirm Yes */
        struct Unit * wagon;
        struct ExecTrace sub;
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH11, "GRADO_CH11", NULL, 0, NULL, 0, &wmId);
        GradoCh11_InitOpeningState();
        GradoCh11_PayPostPrepSubsidy();
        /* Negative control: seizing (18,6) BEFORE grain wagon arrives must NOT clear! */
        VerifySeizeTileDoesNotClear(GRADO_CHAPTER_CH11, 24, 8);
        wagon = GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON);
        EXPECT(wagon != NULL);
        wagon->xPos = 24;
        wagon->yPos = 8;
        gActiveUnit = wagon;
        BeginTrace(&sub);
        HostRunWaitEvents();
        EndTrace();
        EXPECT(GradoCh11_IsGrainDelivered() == 1);
        QueueMenus(menuRation, 2);
        TriggerSeizeClear(24, 8, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH12);
        EXPECT(gPlaySt.partyGoldAmount == 25300u);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH12));
        sChReports[12] = (struct ChapterAlphaReport){ "CH-11", 12, "GRADO_CH11", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-12 (idx 13): Saleh & Ewan join + 3 Chests + DefeatBoss(NEWLYON) --- */
    {
        const int c12[3][2] = { {2,2}, {21,2}, {21,14} };
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH12, "GRADO_CH12", c12, 3, NULL, 0, &wmId);
        GradoCh12_InitOpeningState();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_SALEH) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_EWAN) != NULL);
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        OpenScriptedChestReal(2, 2);
        OpenScriptedChestReal(21, 2);
        OpenScriptedChestReal(21, 14);
        sPathAChestsVerified += 3;
        EXPECT(GradoCh12_CountActiveCoreAxes() == 4);
        /* Build A-rank support Amelia x Duessel + Rein x Reva mid-campaign so they
         * ride through 9 real inter-chapter SRAM save/reload roundtrips into CH-FINAL! */
        RaiseSupportToA(GRADO_CHAR_AMELIA, GRADO_CHAR_DUESSEL);
        RaiseSupportToA(GRADO_CHAR_REIN, GRADO_CHAR_REVA);
        TriggerDefeatBossClear(GRADO_CHAR_BOSS_NEWLYON, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH13);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH13));
        sChReports[13] = (struct ChapterAlphaReport){ "CH-12", 13, "GRADO_CH12", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-13 (idx 14): Tana joins + Village + Choice 6 Wyvern + DefeatAll --- */
    {
        const int v13[1][2] = { {2,2} };
        const int menuWyv[2] = { 1, 0 }; /* STATE_ARMY, Confirm Yes */
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH13, "GRADO_CH13", NULL, 0, v13, 1, &wmId);
        GradoCh13_InitOpeningState();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_TANA) != NULL);
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        VisitRegisteredVillageReal(2, 2);
        QueueMenus(menuWyv, 2);
        TriggerDefeatAllClear(&tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH14);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_WYVERN_ARMY);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH14));
        sChReports[14] = (struct ChapterAlphaReport){ "CH-13", 14, "GRADO_CH13", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-14 (idx 15): Shop #5 + Chest (Defect #2 fix!) + Village + Choice 7 Village + Seize(16,2) --- */
    {
        const int c14[1][2] = { {21,2} };
        const int v14[1][2] = { {2,15} };
        const int menuVil[2] = { 2, 0 }; /* MEDIATE, Confirm Yes */
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH14, "GRADO_CH14", c14, 1, v14, 1, &wmId);
        GradoCh14_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        sForcedTileCmd = TILE_COMMAND_ARMORY;
        EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
        sForcedTileCmd = 0;
        sPathAShopsVerified++;
        VisitRegisteredVillageReal(2, 15);
        OpenScriptedChestReal(21, 2);
        sPathAChestsVerified++;
        QueueMenus(menuVil, 2);
        TriggerSeizeClear(22, 2, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH15);
        EXPECT(gPlaySt.partyGoldAmount == 32300u);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH15));
        sChReports[15] = (struct ChapterAlphaReport){ "CH-14", 15, "GRADO_CH14", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-15 (idx 16): L'Arachel & Dozla join (26/26!) + Shop #6 + Chest + TempleArrival AREA + Seize(15,5) --- */
    {
        const int c15[1][2] = { {20,2} };
        const int menuDual[4] = { 1, 0, 1, 0 }; /* MED=LIMITED (Yes), DATA=JOINT (Yes) */
        struct Unit * envoy;
        struct ExecTrace sub;
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH15, "GRADO_CH15", c15, 1, NULL, 0, &wmId);
        GradoCh15_InitOpeningState();
        EXPECT(GetUnitFromCharId(GRADO_CHAR_LARACHEL) != NULL);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_DOZLA) != NULL);
        /* Confirm ALL 26 playable characters are present and alive in gUnitArrayBlue! */
        for (i = 0; i < 26; i++)
        {
            struct Unit * u = GetUnitFromCharIdAndFaction(kPlayable26[i], FACTION_BLUE);
            EXPECT(u != NULL && !(u->state & US_DEAD));
        }
        sPathARosterRecruited = 26;
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        sForcedTileCmd = TILE_COMMAND_VENDOR;
        EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
        sForcedTileCmd = 0;
        sPathAShopsVerified++;
        OpenScriptedChestReal(20, 2);
        sPathAChestsVerified++;
        QueueMenus(menuDual, 4);
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        EXPECT(envoy != NULL);
        envoy->xPos = 21; envoy->yPos = 7;
        gActiveUnit = envoy;
        BeginTrace(&sub);
        HostRunWaitEvents();
        EndTrace();
        TriggerSeizeClear(21, 7, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH16);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_MED_LIMITED);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_DATA_JOINT);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH16));
        sChReports[16] = (struct ChapterAlphaReport){ "CH-15", 16, "GRADO_CH15", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-16 (idx 17): Defect #1 title fix + Shops #7/#8 (Armory + Vendor) + Vault Chest + WestEscape AREA --- */
    {
        const int c16[1][2] = { {22,14} };
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH16, "GRADO_CH16", c16, 1, NULL, 0, &wmId);
        EXPECT(wmId == GRADO_CHAPTER_CH16); /* Regression check: NOT vanilla 0x4C Narube River! */
        GradoCh16_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        sForcedTileCmd = TILE_COMMAND_ARMORY;
        EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
        sForcedTileCmd = 0;
        sPathAShopsVerified++;
        sForcedTileCmd = TILE_COMMAND_VENDOR;
        EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
        sForcedTileCmd = 0;
        sPathAShopsVerified++;
        OpenScriptedChestReal(22, 14);
        sPathAChestsVerified++;
        TriggerCh16WestEscapeClear(&tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH17);
        EXPECT(gPlaySt.partyGoldAmount == 37300u);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH17));
        sChReports[17] = (struct ChapterAlphaReport){ "CH-16", 17, "GRADO_CH16", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-17 (idx 18): Defect #1 title fix + 3 Chests + Prayer Stele + 5-Phantom AFEV --- */
    {
        const int c17[3][2] = { {3,2}, {22,2}, {22,15} };
        const int v17[1][2] = { {13,2} };
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH17, "GRADO_CH17", c17, 3, v17, 1, &wmId);
        EXPECT(wmId == GRADO_CHAPTER_CH17); /* Regression check: NOT vanilla 0x4D Neleras Peak! */
        GradoCh17_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        VisitRegisteredVillageReal(13, 2);
        OpenScriptedChestReal(3, 2);
        OpenScriptedChestReal(22, 2);
        OpenScriptedChestReal(22, 15);
        sPathAChestsVerified += 3;
        TriggerCh17PhantomsClear(&tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH18);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH18));
        sChReports[18] = (struct ChapterAlphaReport){ "CH-17", 18, "GRADO_CH17", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-18 (idx 19): Choice 9 FourWayPrompt (CENTRAL) + TURN(10) survival + unlocks CH-18X! --- */
    {
        const int v18[1][2] = { {22,14} };
        const int menuDir[2] = { 0, 0 }; /* CENTRAL, Confirm Yes */
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH18, "GRADO_CH18", NULL, 0, v18, 1, &wmId);
        GradoCh18_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        VisitRegisteredVillageReal(22, 14);
        EXPECT(GradoCh18_CaptureRoderich() == 1);
        EXPECT(GradoCh18_TryLundFailedEscape() == 1);
        QueueMenus(menuDir, 2);
        TriggerTurnSurvivalClear(10, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH18X);
        EXPECT(gPlaySt.partyGoldAmount == 42300u);
        sPathACh18Gold = gPlaySt.partyGoldAmount;
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_DIR_CENTRAL);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH18X));
        sChReports[19] = (struct ChapterAlphaReport){ "CH-18", 19, "GRADO_CH18", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-18X (idx 20): Optional Shrine Gaiden + Chest + 5 Memory AREA triggers --- */
    {
        const int c18x[1][2] = { {12,14} };
        int wmId = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CH18X, "GRADO_CH18X", c18x, 1, NULL, 0, &wmId);
        GradoCh18x_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        OpenScriptedChestReal(12, 14);
        sPathAChestsVerified++;
        TriggerCh18xMemoriesClear(&tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CHFINAL);
        EXPECT(gPlaySt.partyGoldAmount == 43800u);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CHFINAL));
        sChReports[20] = (struct ChapterAlphaReport){ "CH-18X", 20, "GRADO_CH18X", 1, 0, 1, tr.mnc2Target, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }

    /* --- CH-FINAL (idx 21): DefeatBoss(BOSS-DREAM) -> MNC4 -> National Overlays -> CharacterEndings --- */
    {
        int wmId = 0, totalCards = 0, deadEp = 0;
        u16 finEnd = 0;
        VerifyChapterSurface(GRADO_CHAPTER_CHFINAL, "GRADO_CHFINAL", NULL, 0, NULL, 0, &wmId);
        GradoChFinal_InitOpeningState();
        TriggerDefeatBossClear(GRADO_CHAR_BOSS_DREAM, &tr);
        EXPECT(tr.hitCredits == 1);
        EXPECT(sMnc4Reached == 1);
        EXPECT(tr.gameOverHit == 0);
        EXPECT(GradoState_ResolveEnding(GRADO_CHAPTER_CHFINAL, &finEnd) == GRADO_STATE_LOAD_VALID);
        EXPECT(finEnd == GRADO_DIR_CENTRAL);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_SEALED, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        /* Verify national CENTRAL bookends + overlays emitted by real bytecode */
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_OPEN) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_CLOSE) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_TRANSITION_SMOOTH) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_LEGITIMACY_COUNCIL) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_RENAIS_LIMITED) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_WYVERN_STATE_ARMY) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_SALTROAD_CONCEDE) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_TRUTH_LIMITED) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_RATION_EVEN) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_VILLAGE_MEDIATE) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_RAUSTEN_MED_LIMITED) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_RAUSTEN_DATA_JOINT) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CENTRAL_RODERICH_CAPTURED) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_LUND_ABANDONED) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CH18X_OPEN) == 1);
        sPathAEndingOverlays = 13; /* 13 active non-retreat overlay domains (+ 14th retreat domain proven in Path B!) */

        /* Verify CharacterEndings: AmeliaxDuessel + ReinxReva paired cards + 22 solo cards = 26! */
        totalCards = RunCharacterEndingsAudit(&sPathAPairedCards, &sPathASoloCards, &deadEp);
        EXPECT(sPathAPairedCards == 2);
        EXPECT(sPathASoloCards == 22);
        EXPECT(totalCards == 26);
        EXPECT(deadEp == 0);
        sPathAFinalGold = gPlaySt.partyGoldAmount;
        EXPECT(sPathAFinalGold == 43800u);
        EXPECT(sPathAShopsVerified == 8);
        EXPECT(sPathAChestsVerified == 19); /* CH-04 (1) + 18 in grado_chest_dispatch.c = 19 total scripted chests */
        EXPECT(sPathAVillagesClosedViaEvent == 12); /* All 12 villages closed through registered village event + TileConfiguration1 */
        EXPECT(sVillageClosureNegControlsPassed >= 5);
        EXPECT(SaveAndReloadAfterMnc4(GRADO_CHAPTER_CHFINAL));
        sChReports[21] = (struct ChapterAlphaReport){ "CH-FINAL", 21, "GRADO_CHFINAL", 1, 0, 1, -1, gPlaySt.partyGoldAmount, CountBlueUnitsAll(), 1, wmId, 1 };
    }
}

/* =========================================================================
 * PATH B: Continuous 20-Chapter Optional-Skipped Playthrough + All 4 Core
 *         Axis Retreats (Duessel/Natasha/Knoll/Cormag) + Ordinary Permadeath
 *         (Odo/Rein/L'Arachel) + Zero Softlock + 39,800G + Retreat Overlays!
 * ========================================================================= */
static u32 sPathBFinalGold = 0;
static int sPathBChaptersCleared = 0;
static int sPathBFalkSkipped = 0;
static int sPathBCh15BothAbsent = 0;
static int sPathBRetreatOverlays = 0;
static int sPathBDeadEpitaphs = 0;
static int sPathBPairedDisqualified = 0;
static int sPathBAmeliaGameOverNegControl = 0;

static void RunPathB_20ChaptersRetreatMatrix(void)
{
    struct ExecTrace tr;
    u16 val = 0;
    int paired = 0, solo = 0, deadEp = 0;

    ResetCampaignStart();

    /* CH-00: Retire DUESSEL -> zero Game Over -> DefeatBoss(RAIDER) -> MNC2(CH-01)! */
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    GradoCh00_InitOpeningState();
    SimulateCoreRetreat(GRADO_CHAR_DUESSEL);
    TriggerDefeatBossClear(GRADO_CHAR_BOSS_CH00_RAIDER, &tr);
    EXPECT(tr.mnc2Target == CHAPTER_L_1);
    EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH00_END_01_DUESSEL_ABSENT) == 1);
    EXPECT(SaveAndReloadBetweenChapters(CHAPTER_L_1));
    sChReports[0].retreatPass = 1; sPathBChaptersCleared++;

    /* CH-01: Retire NATASHA -> zero Game Over -> DefeatAll -> MNC2(CH-02)! */
    GradoCh01_InitOpeningState();
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    GradoCh01_VisitVillage1();
    GradoCh01_VisitVillage2();
    SimulateCoreRetreat(GRADO_CHAR_NATASHA);
    TriggerDefeatAllClear(&tr);
    EXPECT(tr.mnc2Target == CHAPTER_L_2);
    EXPECT(SaveAndReloadBetweenChapters(CHAPTER_L_2));
    sChReports[1].retreatPass = 1; sPathBChaptersCleared++;

    /* CH-02: Retired Duessel cannot seize & not force-deployed; Amelia seizes (14,1) cleanly! */
    GradoCh02_InitOpeningState();
    EXPECT(!IsCharacterForceDeployed_(GRADO_CHAR_DUESSEL));
    EXPECT(CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_DUESSEL)) == FALSE);
    EXPECT(CanUnitSeize(GetUnitFromCharId(GRADO_CHAR_AMELIA)) == TRUE);
    GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_COUNCIL);
    GradoCh02_GrantCivicFunds();
    GradoCh02_RecruitOdo();
    GradoCh02_RecruitPerrin();
    TriggerSeizeClear(14, 1, &tr);
    EXPECT(tr.mnc2Target == CHAPTER_L_3);
    EXPECT(SaveAndReloadBetweenChapters(CHAPTER_L_3));
    sChReports[2].retreatPass = 1; sPathBChaptersCleared++;

    /* CH-03: Cormag joins, then retire KNOLL -> DefeatAll -> MNC2(CH-04)! */
    GradoCh03_InitOpeningState();
    SimulateCoreRetreat(GRADO_CHAR_KNOLL);
    TriggerDefeatAllClear(&tr);
    EXPECT(tr.mnc2Target == CHAPTER_L_4);
    EXPECT(SaveAndReloadBetweenChapters(CHAPTER_L_4));
    sChReports[3].retreatPass = 1; sPathBChaptersCleared++;

    /* CH-04: Recruit Rein, raise ReinxReva A-rank (Rein dies in CH-06),
     * retire CORMAG (all 4 core axes now retired!) + permadeath ODO -> AREA Escape! */
    GradoCh04_InitOpeningState();
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    GradoCh04_RecruitRein();
    RaiseSupportToA(GRADO_CHAR_REIN, GRADO_CHAR_REVA);
    GradoCh04_VisitVillage();
    GradoCh04_VisitHouse();
    OpenScriptedChestReal(14, 3);
    SimulateCoreRetreat(GRADO_CHAR_CORMAG);
    SimulateOrdinaryPermadeath(GRADO_CHAR_ODO, CHAPTER_L_4);
    TriggerCh04EscapeClear(&tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH05);
    EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH05));
    sChReports[4].retreatPass = 1; sPathBChaptersCleared++;

    /* CH-05: Skip Lyon's Box -> Seize(15,5) -> MNC2 skips CH-05X directly to CH-06! */
    GradoCh05_InitOpeningState();
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    GradoCh05_VisitSteward();
    OpenScriptedChestReal(13, 10); /* +1,500G; do NOT open (8,2) Lyon Box! */
    EXPECT(GradoCh05_IsCh05xUnlocked() == 0);
    TriggerSeizeClear(15, 5, &tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH06);
    EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH06));
    sChReports[5].retreatPass = 1;
    sChReports[6].retreatPass = 1; /* CH-05X safely bypassed */
    sPathBChaptersCleared++;

    /* CH-06: Permadeath REIN (explicitly DEFEAT_DIED, NOT vanilla Innes retreater!) -> Seize(17,6) */
    {
        const int mRen[2] = { 1, 0 };
        GradoCh06_InitOpeningState();
        GradoCh06_VisitNorthVillage();
        SimulateOrdinaryPermadeath(GRADO_CHAR_REIN, GRADO_CHAPTER_CH06);
        QueueMenus(mRen, 2);
        TriggerSeizeClear(22, 8, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH07);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH07));
        sChReports[7].retreatPass = 1; sPathBChaptersCleared++;
    }

    /* CH-07: Cormag retired -> Falk NOT recruited, zero softlock -> DefeatBoss(DELVIN) */
    GradoCh07_InitOpeningState();
    EXPECT(GradoCh07_IsCormagActive() == 0);
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(GradoCh07_TryRecruitFalk() == 0);
    EXPECT(GetUnitFromCharIdAndFaction(GRADO_CHAR_FALK, FACTION_BLUE) == NULL);
    sPathBFalkSkipped = 1;
    TriggerDefeatBossClear(GRADO_CHAR_BOSS_CH07_DELVIN, &tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH08);
    EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH08));
    sChReports[8].retreatPass = 1; sPathBChaptersCleared++;

    /* CH-08: Seize(13,4) */
    {
        const int mSalt[2] = { 1, 0 };
        GradoCh08_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        GradoCh08_VisitVillage();
        GradoCh08_OpenChest();
        QueueMenus(mSalt, 2);
        TriggerSeizeClear(15, 6, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH09);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH09));
        sChReports[9].retreatPass = 1; sPathBChaptersCleared++;
    }

    /* CH-09: Natasha retired -> Medical Network degrades cleanly to WEAK -> TURN(8) survival */
    GradoCh09_InitOpeningState();
    GradoCh09_VisitVillage();
    GradoCh09_VisitReliefStation();
    TriggerTurnSurvivalClear(8, &tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH10);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH09, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_MEDNET_WEAK);
    EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH10));
    sChReports[10].retreatPass = 1; sPathBChaptersCleared++;

    /* CH-10: TURN(10) survival */
    {
        const int mTr[2] = { 1, 0 };
        GradoCh10_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        OpenScriptedChestReal(16, 1);
        QueueMenus(mTr, 2);
        TriggerTurnSurvivalClear(10, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH11);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH11));
        sChReports[11].retreatPass = 1; sPathBChaptersCleared++;
    }

    /* CH-11: Delivery AREA + Seize_(18,6) */
    {
        const int mRat[2] = { 2, 0 };
        struct Unit * wagon;
        struct ExecTrace sub;
        GradoCh11_InitOpeningState();
        wagon = GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON);
        wagon->xPos = 24; wagon->yPos = 8; gActiveUnit = wagon;
        BeginTrace(&sub);
        HostRunWaitEvents();
        EndTrace();
        EXPECT(GradoCh11_IsGrainDelivered() == 1);
        QueueMenus(mRat, 2);
        TriggerSeizeClear(24, 8, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH12);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH12));
        sChReports[12].retreatPass = 1; sPathBChaptersCleared++;
    }

    /* CH-12: 0 active core axes -> DefeatBoss(NEWLYON) */
    GradoCh12_InitOpeningState();
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    OpenScriptedChestReal(21, 14);
    EXPECT(GradoCh12_CountActiveCoreAxes() == 0);
    TriggerDefeatBossClear(GRADO_CHAR_BOSS_NEWLYON, &tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH13);
    EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH13));
    sChReports[13].retreatPass = 1; sPathBChaptersCleared++;

    /* CH-13: Cormag retired -> still clearable with Wyvern choice -> DefeatAll */
    {
        const int mWyv[2] = { 1, 0 };
        GradoCh13_InitOpeningState();
        GradoCh13_VisitVillage();
        QueueMenus(mWyv, 2);
        TriggerDefeatAllClear(&tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH14);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH14));
        sChReports[14].retreatPass = 1; sPathBChaptersCleared++;
    }

    /* CH-14: Seize(16,2) */
    {
        const int mVil[2] = { 2, 0 };
        GradoCh14_InitOpeningState();
        GradoCh14_VisitVillage();
        QueueMenus(mVil, 2);
        TriggerSeizeClear(22, 2, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH15);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH15));
        sChReports[15].retreatPass = 1; sPathBChaptersCleared++;
    }

    /* CH-15: BOTH Natasha & Knoll retired -> absent flags set, LIMITED + JOINT substituted, zero menu hang -> AREA + Seize(15,5) */
    {
        struct Unit * envoy;
        struct ExecTrace sub;
        GradoCh15_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        OpenScriptedChestReal(20, 2);
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        envoy->xPos = 21; envoy->yPos = 7; gActiveUnit = envoy;
        BeginTrace(&sub);
        HostRunWaitEvents();
        EndTrace();
        TriggerSeizeClear(21, 7, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH16);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_MED_NATASHA_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_DATA_KNOLL_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_MED_LIMITED);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_DATA_JOINT);
        sPathBCh15BothAbsent = 1;
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH16));
        sChReports[16].retreatPass = 1; sPathBChaptersCleared++;
    }

    /* CH-16: Permadeath L'ARACHEL -> WestEscape AREA */
    GradoCh16_InitOpeningState();
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    OpenScriptedChestReal(22, 14);
    SimulateOrdinaryPermadeath(GRADO_CHAR_LARACHEL, GRADO_CHAPTER_CH16);
    TriggerCh16WestEscapeClear(&tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH17);
    EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH17));
    sChReports[17].retreatPass = 1; sPathBChaptersCleared++;

    /* CH-17: Skip Prayer Stele -> CH-18X stays locked -> 5-Phantom AFEV */
    GradoCh17_InitOpeningState();
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    OpenScriptedChestReal(22, 15); /* +3,000G */
    TriggerCh17PhantomsClear(&tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH18);
    EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CH18));
    sChReports[18].retreatPass = 1; sPathBChaptersCleared++;

    /* CH-18: Duessel retired -> FORCED_TRANSITION + TURN(10) survival skips CH-18X directly to CH-FINAL! */
    {
        const int mDir[2] = { 3, 0 }; /* RECKONING, Confirm Yes */
        GradoCh18_InitOpeningState();
        QueueMenus(mDir, 2);
        TriggerTurnSurvivalClear(10, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CHFINAL);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH18_FORCED_TRANSITION, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CHFINAL));
        sChReports[19].retreatPass = 1;
        sChReports[20].retreatPass = 1; /* CH-18X safely bypassed */
        sPathBChaptersCleared++;
    }

    /* CH-FINAL: DefeatBoss(BOSS-DREAM) -> MNC4 at 39,800G with CH18X_ABSENT + all 4 retreat overlays! */
    GradoChFinal_InitOpeningState();
    TriggerDefeatBossClear(GRADO_CHAR_BOSS_DREAM, &tr);
    EXPECT(tr.hitCredits == 1);
    EXPECT(sMnc4Reached == 1);
    EXPECT(tr.gameOverHit == 0);
    EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_CH18X_ABSENT) == 1);
    EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_RECKONING_RETREAT_DUESSEL) == 1);
    EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_RETREAT_KNOLL) == 1);
    EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_RETREAT_CORMAG) == 1);
    EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_ENDING_RECKONING_RETREAT_NATASHA) == 1);
    sPathBRetreatOverlays = 4;
    sPathBFinalGold = gPlaySt.partyGoldAmount;
    EXPECT(sPathBFinalGold == 41300u);

    /* Verify production BWL SRAM serialization & RAM-wipe reload preserved every
     * ordinary-permadeath death location across 20 chapters of inter-chapter saves! */
    EXPECT(SaveAndReloadAfterMnc4(GRADO_CHAPTER_CHFINAL));
    {
        static const struct { u8 pid; u8 expectDeathCh; } kDead3[3] = {
            { GRADO_CHAR_ODO,      CHAPTER_L_4        },
            { GRADO_CHAR_REIN,     GRADO_CHAPTER_CH06 },
            { GRADO_CHAR_LARACHEL, GRADO_CHAPTER_CH16 },
        };
        int k;
        for (k = 0; k < 3; k++)
        {
            struct UnitUsageStats * bwl = GetPidStats(kDead3[k].pid);
            char expectedChTitle[256];
            char expectedEp[512];
            const char * endingStr;
            EXPECT(bwl != NULL);
            EXPECT(bwl->deathLoc == kDead3[k].expectDeathCh);
            EXPECT(bwl->deathSkirm == 0);
            DecodeMsgDataHuffmanInto(
                GetROMChapterStruct(kDead3[k].expectDeathCh)->chapTitleTextId,
                expectedChTitle, sizeof(expectedChTitle));
            DecodeMsgDataHuffmanInto(
                GradoEnding_GetPermadeathEpitaphTextId(kDead3[k].pid),
                expectedEp, sizeof(expectedEp));
            endingStr = GetPidDefeatedEndingString(kDead3[k].pid);
            EXPECT(endingStr != NULL);
            EXPECT(strstr(endingStr, expectedChTitle) != NULL);
            EXPECT(strstr(endingStr, expectedEp) != NULL);
        }
        sBwlSramRoundtripVerified = 1;
    }

    /* Rein died -> ReinxReva A-rank paired ending MUST be disqualified (paired == 0), and
     * Odo, Rein, L'Arachel MUST all emit their permadeath epitaphs & death locations! */
    RunCharacterEndingsAudit(&paired, &solo, &deadEp);
    EXPECT(paired == 0);
    EXPECT(deadEp == 3);
    sPathBPairedDisqualified = 1;
    sPathBDeadEpitaphs = deadEp;
    sChReports[21].retreatPass = 1;
    sPathBChaptersCleared++;
    EXPECT(sPathBChaptersCleared == 20);

    /* Negative control (Finding 2): zeroing the serialized BWL region in SRAM and
     * wiping RAM before ReadPidStats MUST lose all recorded death locations & chapter titles! */
    {
        static const struct { u8 pid; u8 expectDeathCh; } kDead3[3] = {
            { GRADO_CHAR_ODO,      CHAPTER_L_4        },
            { GRADO_CHAR_REIN,     GRADO_CHAPTER_CH06 },
            { GRADO_CHAR_LARACHEL, GRADO_CHAPTER_CH16 },
        };
        int k;
        memset(gSram->gameSaveBlocks[SAVE_ID_GAME0].pidStats, 0,
               sizeof(gSram->gameSaveBlocks[SAVE_ID_GAME0].pidStats));
        memset(gPidStatsData, 0, sizeof(gPidStatsData));
        ReadPidStats(gSram->gameSaveBlocks[SAVE_ID_GAME0].pidStats);
        for (k = 0; k < 3; k++)
        {
            struct UnitUsageStats * bwl = GetPidStats(kDead3[k].pid);
            char expectedChTitle[256];
            const char * endingStr;
            EXPECT(bwl != NULL);
            EXPECT(bwl->deathLoc == 0);
            EXPECT(bwl->deathLoc != kDead3[k].expectDeathCh);
            DecodeMsgDataHuffmanInto(
                GetROMChapterStruct(kDead3[k].expectDeathCh)->chapTitleTextId,
                expectedChTitle, sizeof(expectedChTitle));
            endingStr = GetPidDefeatedEndingString(kDead3[k].pid);
            EXPECT(endingStr != NULL);
            EXPECT(strstr(endingStr, expectedChTitle) == NULL);
        }
        sBwlSramZeroNegControl = 1;
    }

    /* Negative control (Finding 4): Defeat Amelia through production DisplayDefeatTalkForPid
     * with event execution enabled (matching retreat controls), verifying gDefeatTalkList
     * lookup, event execution, EVFLAG_GAMEOVER, and Wait-event ForceGameOver routing — plus
     * verifying non-lord and unlisted PIDs do NOT trigger Game Over! */
    {
        /* (a) Wildcard chapter=0xFF entry on CH-FINAL (.event = EventScr_GradoCh00_GameOverAmelia) */
        ClearFlag(EVFLAG_GAMEOVER);
        sGameOverEventCalled = 0;
        gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL;
        BeginTrace(&tr);
        DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA);
        EndTrace();
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH00_GAMEOVER_AMELIA_PART1) == 1);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 1);
        BeginTrace(&tr);
        HostRunWaitEvents();
        EndTrace();
        EXPECT(sGameOverEventCalled == 1);

        /* (b) Chapter-specific .event entry on CH-00 */
        ClearFlag(EVFLAG_GAMEOVER);
        sGameOverEventCalled = 0;
        gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
        BeginTrace(&tr);
        DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA);
        EndTrace();
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH00_GAMEOVER_AMELIA_PART1) == 1);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 1);

        /* (c) Chapter-specific .msg entry on CH-01 (flag = EVFLAG_GAMEOVER via SetPidDefeatedFlag) */
        ClearFlag(EVFLAG_GAMEOVER);
        sGameOverEventCalled = 0;
        gPlaySt.chapterIndex = CHAPTER_L_1;
        BeginTrace(&tr);
        DisplayDefeatTalkForPid(GRADO_CHAR_AMELIA);
        EndTrace();
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH01_GAMEOVER_AMELIA) == 1);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 1);
        sPathBAmeliaGameOverNegControl = 1;

        /* (d) Negative controls: non-lord unit (Odo) and missing PID (0xFE) must NOT trigger Game Over */
        ClearFlag(EVFLAG_GAMEOVER);
        sGameOverEventCalled = 0;
        gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL;
        BeginTrace(&tr);
        DisplayDefeatTalkForPid(GRADO_CHAR_ODO);
        EndTrace();
        EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
        EXPECT(sGameOverEventCalled == 0);

        BeginTrace(&tr);
        DisplayDefeatTalkForPid(0xFE);
        EndTrace();
        EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
        EXPECT(sGameOverEventCalled == 0);
        sDefeatTalkNonLordNegControl = 1;
    }
}

/* =========================================================================
 * PATH C: All 4 Parallel National Directions End-to-End (CH-18 -> CH-FINAL
 *         -> MNC4 -> CharacterEndings), No 5th Ending, + 44 Support Chains
 *         (132 C/B/A Huffman-decoded) & 74 Ending Scenes Inventory Audit!
 * ========================================================================= */
static int sPathCDirectionsVerified = 0;
static int sPathCNoFifthEnding = 0;
static int sSupportChainsVerified = 0;
static int sSupportConversationsVerified = 0;
static int sEndingScenesTotal = 0;

static void RunPathC_FourDirectionsAndFullTables(void)
{
    static const struct {
        u16 dir;
        int menuIdx;
        u16 openMsg;
        u16 talkMsg;
        u16 closeMsg;
        u16 odoSoloMsg;
        u16 natashaSoloMsg;
        u16 cormagTanaPairMsg;
    } kDirs[4] = {
        { GRADO_DIR_CENTRAL,   0, GRADO_MSG_SCN_ENDING_CENTRAL_OPEN,   GRADO_MSG_SCN_ENDING_CENTRAL_TALK,   GRADO_MSG_SCN_ENDING_CENTRAL_CLOSE,   GRADO_MSG_END_SOLO_ODO_CENTRAL,   GRADO_MSG_END_SOLO_NATASHA,         GRADO_MSG_END_PAIR_SUP_019 },
        { GRADO_DIR_AUTONOMY,  1, GRADO_MSG_SCN_ENDING_AUTONOMY_OPEN,  GRADO_MSG_SCN_ENDING_AUTONOMY_TALK,  GRADO_MSG_SCN_ENDING_AUTONOMY_CLOSE,  GRADO_MSG_END_SOLO_ODO,           GRADO_MSG_END_SOLO_NATASHA,         GRADO_MSG_END_PAIR_SUP_019 },
        { GRADO_DIR_FOREIGN,   2, GRADO_MSG_SCN_ENDING_FOREIGN_OPEN,   GRADO_MSG_SCN_ENDING_FOREIGN_TALK,   GRADO_MSG_SCN_ENDING_FOREIGN_CLOSE,   GRADO_MSG_END_SOLO_ODO,           GRADO_MSG_END_SOLO_NATASHA_FOREIGN, GRADO_MSG_END_PAIR_SUP_019_FOREIGN },
        { GRADO_DIR_RECKONING, 3, GRADO_MSG_SCN_ENDING_RECKONING_OPEN, GRADO_MSG_SCN_ENDING_RECKONING_TALK, GRADO_MSG_SCN_ENDING_RECKONING_CLOSE, GRADO_MSG_END_SOLO_ODO_RECKONING, GRADO_MSG_END_SOLO_NATASHA,         GRADO_MSG_END_PAIR_SUP_019 },
    };
    int d, i;
    u16 seenOpen[4] = { 0 };

    /* Negative control: invalid 5th direction MUST be rejected */
    ResetCampaignStart();
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH18;
    GradoCh18_ApplyDirectionChoice(5);
    EXPECT(gEventSlots[EVT_SLOT_C] == 0);
    {
        u16 v = 0;
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, &v) == GRADO_STATE_VALUE_UNSET);
    }
    sPathCNoFifthEnding = 1;

    for (d = 0; d < 4; d++)
    {
        struct ExecTrace tr;
        const int mDir[2] = { kDirs[d].menuIdx, 0 };
        u16 resolved = 0;
        const struct CharacterEndingEnt * odoEnt = NULL;
        const struct CharacterEndingEnt * natEnt = NULL;
        const struct CharacterEndingEnt * ctEnt = NULL;

        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH18;
        GradoCh18_InitOpeningState();
        QueueMenus(mDir, 2);
        TriggerTurnSurvivalClear(10, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CHFINAL);
        EXPECT(SaveAndReloadBetweenChapters(GRADO_CHAPTER_CHFINAL));

        GradoChFinal_InitOpeningState();
        TriggerDefeatBossClear(GRADO_CHAR_BOSS_DREAM, &tr);
        EXPECT(tr.hitCredits == 1);
        EXPECT(sMnc4Reached == 1);
        EXPECT(GradoState_ResolveEnding(GRADO_CHAPTER_CHFINAL, &resolved) == GRADO_STATE_LOAD_VALID);
        EXPECT(resolved == kDirs[d].dir);
        EXPECT(CountTextShown(&tr, kDirs[d].openMsg) == 1);
        EXPECT(CountTextShown(&tr, kDirs[d].talkMsg) == 1);
        EXPECT(CountTextShown(&tr, kDirs[d].closeMsg) == 1);

        seenOpen[d] = kDirs[d].openMsg;
        for (i = 0; i < d; i++)
            EXPECT(seenOpen[i] != seenOpen[d]);

        /* Verify direction-sensitive solo & paired epilogue dispatch via real EndingRules! */
        for (i = 0; gCharacterEndings_Eirika[i].type != CHARACTER_ENDING_NONE; i++)
        {
            const struct CharacterEndingEnt * e = &gCharacterEndings_Eirika[i];
            if (e->type == CHARACTER_ENDING_SOLO && e->pidA == GRADO_CHAR_ODO) odoEnt = e;
            if (e->type == CHARACTER_ENDING_SOLO && e->pidA == GRADO_CHAR_NATASHA) natEnt = e;
            if (e->type == CHARACTER_ENDING_PAIRED && GradoEnding_IsPair(e, GRADO_CHAR_CORMAG, CHARACTER_TANA)) ctEnt = e;
        }
        EXPECT(odoEnt != NULL && natEnt != NULL && ctEnt != NULL);
        EXPECT(GradoEnding_ResolveEndingTextId(odoEnt, NULL, NULL) == (int)kDirs[d].odoSoloMsg);
        EXPECT(GradoEnding_ResolveEndingTextId(natEnt, NULL, NULL) == (int)kDirs[d].natashaSoloMsg);
        EXPECT(GradoEnding_ResolveEndingTextId(ctEnt, NULL, NULL) == (int)kDirs[d].cormagTanaPairMsg);
        sPathCDirectionsVerified++;
    }
    EXPECT(sPathCDirectionsVerified == 4);

    /* Verify all 44 support chains (132 C/B/A Huffman-decoded strings) in real gSupportTalkList */
    for (i = 0; gSupportTalkList[i].unitA != 0xFFFF; i++)
    {
        int r;
        EXPECT(gSupportTalkList[i].unitA != gSupportTalkList[i].unitB);
        for (r = 0; r < 3; r++)
        {
            char buf[2048];
            EXPECT(gSupportTalkList[i].msgSupports[r] != 0);
            DecodeMsgDataHuffmanInto(gSupportTalkList[i].msgSupports[r], buf, sizeof(buf));
            EXPECT(buf[0] != '\0');
            sSupportConversationsVerified++;
        }
        sSupportChainsVerified++;
    }
    EXPECT(sSupportChainsVerified == 44);
    EXPECT(sSupportConversationsVerified == 132);

    /* Verify all 44 paired + 26 solo + 4 national = 74 ending scenes in real gCharacterEndings_Eirika */
    {
        int nPaired = 0, nSolo = 0;
        for (i = 0; gCharacterEndings_Eirika[i].type != CHARACTER_ENDING_NONE; i++)
        {
            char buf[2048];
            DecodeMsgDataHuffmanInto(gCharacterEndings_Eirika[i].textId, buf, sizeof(buf));
            EXPECT(buf[0] != '\0');
            if (gCharacterEndings_Eirika[i].type == CHARACTER_ENDING_PAIRED) nPaired++;
            else if (gCharacterEndings_Eirika[i].type == CHARACTER_ENDING_SOLO) nSolo++;
        }
        EXPECT(nPaired == 44 && nSolo == 26);
        sEndingScenesTotal = 4 + nSolo + nPaired;
        EXPECT(sEndingScenesTotal == 74);
    }
}

static int sArmoryShopPlanVerified = 0;
static int sArmoryZeroOwnedFinalElixirs = 0;
static int sArmoryOneOwnedFinalElixirs = 0;

static void RunSimulatedShopSession(
    uint8_t pid,
    int ch_idx,
    int is_vendor,
    uint32_t * io_gold,
    uint8_t lance_rank,
    uint8_t axe_rank,
    int is_promoted,
    int level,
    uint8_t inv[5],
    const uint8_t shop_items[20],
    const uint32_t shop_prices[20],
    int shop_cnt,
    int * out_buys)
{
    uint8_t start_inv[5];
    uint8_t want[4];
    int n_want;
    int want_pos = 0;
    int buys = 0;
    int guard;

    memcpy(start_inv, inv, sizeof(start_inv));
    n_want = is_vendor
        ? m10_build_vendor_shopping_list(pid, ch_idx, *io_gold, is_promoted, level, inv, want)
        : m10_build_armory_shopping_list(
            pid, ch_idx, *io_gold, lance_rank, axe_rank, is_promoted, level, inv, want);

    for (guard = 0; guard < 16; ++guard)
    {
        int idx = m10_armory_select_next_purchase(
            start_inv, inv, want, n_want, &want_pos,
            shop_items, shop_prices, shop_cnt, *io_gold);
        int free_slot = -1;
        int s;

        if (idx < 0)
            break;
        EXPECT(shop_prices[idx] <= *io_gold);
        for (s = 0; s < 5; ++s)
        {
            if (inv[s] == 0)
            {
                free_slot = s;
                break;
            }
        }
        EXPECT(free_slot >= 0);
        inv[free_slot] = shop_items[idx];
        *io_gold -= shop_prices[idx];
        ++buys;
    }
    EXPECT(guard < 16);
    if (out_buys != NULL)
        *out_buys = buys;
}

static void RunArmoryShoppingPlanRegressions(void)
{
    static const uint8_t kCh16ArmoryItems[20] = {
        ITEM_SWORD_SILVER, ITEM_LANCE_SILVER, ITEM_AXE_SILVER, ITEM_BOW_SILVER
    };
    static const uint32_t kCh16ArmoryPrices[20] = {
        1500u, 1200u, 1000u, 1600u
    };
    static const uint8_t kCh16VendorItems[20] = {
        ITEM_ELIXIR, ITEM_CHESTKEY, ITEM_MASTERSEAL
    };
    static const uint32_t kCh16VendorPrices[20] = {
        3000u, 300u, 20000u
    };
    int buys = 0;

    /* Verify shared header item/PID constants match real FE8 constants. */
    EXPECT(M10_SHOP_ITEM_LANCE_STEEL == ITEM_LANCE_STEEL);
    EXPECT(M10_SHOP_ITEM_LANCE_SILVER == ITEM_LANCE_SILVER);
    EXPECT(M10_SHOP_ITEM_LANCE_KILLER == ITEM_LANCE_KILLER);
    EXPECT(M10_SHOP_ITEM_LANCE_JAVELIN == ITEM_LANCE_JAVELIN);
    EXPECT(M10_SHOP_ITEM_AXE_STEEL == ITEM_AXE_STEEL);
    EXPECT(M10_SHOP_ITEM_AXE_SILVER == ITEM_AXE_SILVER);
    EXPECT(M10_SHOP_ITEM_CHESTKEY == ITEM_CHESTKEY);
    EXPECT(M10_SHOP_ITEM_ELIXIR == ITEM_ELIXIR);
    EXPECT(M10_SHOP_ITEM_MASTERSEAL == ITEM_MASTERSEAL);
    EXPECT(M10_SHOP_ITEM_AXE_GARM == ITEM_AXE_GARM);
    EXPECT(M10_SHOP_PID_CORMAG == GRADO_CHAR_CORMAG);
    EXPECT(M10_SHOP_PID_SALEH == GRADO_CHAR_SALEH);
    EXPECT(M10_SHOP_PID_DOZLA == GRADO_CHAR_DOZLA);
    EXPECT(M10_SHOP_PID_DUESSEL == GRADO_CHAR_DUESSEL);
    EXPECT(M10_SHOP_PID_TANA == GRADO_CHAR_TANA);

    /* Partial-budget regressions across CH-02, CH-08, and CH-14 Armories:
     * when the 1st item is already held, remaining budget must not over-reserve its price. */
    {
        uint8_t inv_du[5] = { ITEM_LANCE_STEEL, 0, 0, 0, 0 };
        uint8_t inv_cm[5] = { ITEM_LANCE_STEEL, ITEM_LANCE_STEEL, 0, 0, 0 };
        uint8_t inv_du14[5] = { ITEM_LANCE_SILVER, 0, 0, 0, 0 };
        uint8_t want[4];
        int n_want;

        n_want = m10_build_armory_shopping_list(GRADO_CHAR_DUESSEL, 2, 500u, 181u, 181u, 1, 8, inv_du, want);
        EXPECT(n_want == 1 && want[0] == ITEM_AXE_STEEL);
        n_want = m10_build_armory_shopping_list(GRADO_CHAR_DUESSEL, 2, 359u, 181u, 181u, 1, 8, inv_du, want);
        EXPECT(n_want == 0);
        n_want = m10_build_armory_shopping_list(GRADO_CHAR_CORMAG, 9, 500u, 121u, 0u, 0, 14, inv_cm, want);
        EXPECT(n_want == 1 && want[0] == ITEM_LANCE_JAVELIN);
        n_want = m10_build_armory_shopping_list(GRADO_CHAR_DUESSEL, 9, 500u, 181u, 181u, 1, 12, inv_du, want);
        EXPECT(n_want == 1 && want[0] == ITEM_AXE_STEEL);
        n_want = m10_build_armory_shopping_list(GRADO_CHAR_DUESSEL, 15, 1200u, 181u, 181u, 1, 15, inv_du14, want);
        EXPECT(n_want == 1 && want[0] == ITEM_AXE_SILVER);
    }

    /* Case 1: Duessel starts with 0 Elixirs and sufficient funds -> CH-16 Vendor requests 2, buys 2, ends with 2. */
    {
        uint8_t inv[5] = { ITEM_AXE_GARM, ITEM_AXE_SILVER, ITEM_LANCE_SILVER, 0, 0 };
        uint8_t want[4];
        uint32_t gold = 12000u;
        int n_want = m10_build_vendor_shopping_list(
            GRADO_CHAR_DUESSEL, 17, gold, 1, 15, inv, want);

        EXPECT(n_want == 2);
        EXPECT(want[0] == ITEM_ELIXIR && want[1] == ITEM_ELIXIR);
        EXPECT(m10_armory_target_count_for_want(inv, want, 0) == 1);
        EXPECT(m10_armory_target_count_for_want(inv, want, 1) == 2);

        RunSimulatedShopSession(
            GRADO_CHAR_DUESSEL, 17, 1, &gold, 181u, 181u, 1, 15,
            inv, kCh16VendorItems, kCh16VendorPrices, 3, &buys);
        EXPECT(buys == 2);
        sArmoryZeroOwnedFinalElixirs = m10_armory_count_item(inv, ITEM_ELIXIR);
        EXPECT(sArmoryZeroOwnedFinalElixirs == 2);
        EXPECT(gold == 6000u);
    }

    /* Case 2 (Finding 1): Duessel starts with 1 Elixir and sufficient funds ->
     * CH-16 Vendor requests 1 additional Elixir, target count is 1 + 1 = 2, buys 1, ends with 2. */
    {
        uint8_t inv[5] = { ITEM_AXE_GARM, ITEM_AXE_SILVER, ITEM_LANCE_SILVER, ITEM_ELIXIR, 0 };
        uint8_t want[4];
        uint32_t gold = 12000u;
        int n_want = m10_build_vendor_shopping_list(
            GRADO_CHAR_DUESSEL, 17, gold, 1, 15, inv, want);

        EXPECT(n_want == 1);
        EXPECT(want[0] == ITEM_ELIXIR);
        EXPECT(m10_armory_target_count_for_want(inv, want, 0) == 2);

        RunSimulatedShopSession(
            GRADO_CHAR_DUESSEL, 17, 1, &gold, 181u, 181u, 1, 15,
            inv, kCh16VendorItems, kCh16VendorPrices, 3, &buys);
        EXPECT(buys == 1);
        sArmoryOneOwnedFinalElixirs = m10_armory_count_item(inv, ITEM_ELIXIR);
        EXPECT(sArmoryOneOwnedFinalElixirs == 2);
        EXPECT(gold == 9000u);
    }

    /* Case 3: Duessel starts with 1 Elixir and also needs Silver Axe + Silver Lance ->
     * buys Elixir at CH-16 Vendor and Silver Axe + Silver Lance at CH-16 Armory! */
    {
        uint8_t inv[5] = { ITEM_AXE_GARM, ITEM_ELIXIR, 0, 0, 0 };
        uint32_t gold = 9500u;
        int buys_v = 0, buys_a = 0;

        RunSimulatedShopSession(
            GRADO_CHAR_DUESSEL, 17, 1, &gold, 181u, 181u, 1, 15,
            inv, kCh16VendorItems, kCh16VendorPrices, 3, &buys_v);
        RunSimulatedShopSession(
            GRADO_CHAR_DUESSEL, 17, 0, &gold, 181u, 181u, 1, 15,
            inv, kCh16ArmoryItems, kCh16ArmoryPrices, 4, &buys_a);
        EXPECT(buys_v == 1 && buys_a == 2);
        EXPECT(m10_armory_count_item(inv, ITEM_AXE_SILVER) == 1);
        EXPECT(m10_armory_count_item(inv, ITEM_LANCE_SILVER) == 1);
        EXPECT(m10_armory_count_item(inv, ITEM_ELIXIR) == 2);
        EXPECT(gold == 4300u);
    }

    /* Case 3b: Duessel starts with 9,500G, 0 Elixirs, no Garm, and no Silver weapons ->
     * Vendor buys Chest Key (300G) + 2 Elixirs (6,000G) leaving 3,200G, then Armory buys
     * both Silver Axe (1,000G) + Silver Lance (1,200G) leaving 1,000G (no double-reserved Vendor budget). */
    {
        uint8_t inv[5] = { 0, 0, 0, 0, 0 };
        uint32_t gold = 9500u;
        int buys_v = 0, buys_a = 0;

        RunSimulatedShopSession(
            GRADO_CHAR_DUESSEL, 17, 1, &gold, 181u, 181u, 1, 15,
            inv, kCh16VendorItems, kCh16VendorPrices, 3, &buys_v);
        EXPECT(buys_v == 3);
        EXPECT(gold == 3200u);
        RunSimulatedShopSession(
            GRADO_CHAR_DUESSEL, 17, 0, &gold, 181u, 181u, 1, 15,
            inv, kCh16ArmoryItems, kCh16ArmoryPrices, 4, &buys_a);
        EXPECT(buys_a == 2);
        EXPECT(m10_armory_count_item(inv, ITEM_CHESTKEY) == 1);
        EXPECT(m10_armory_count_item(inv, ITEM_ELIXIR) == 2);
        EXPECT(m10_armory_count_item(inv, ITEM_AXE_SILVER) == 1);
        EXPECT(m10_armory_count_item(inv, ITEM_LANCE_SILVER) == 1);
        EXPECT(gold == 1000u);
    }

    /* Case 3c: Duessel starts with 5,500G, 0 Elixirs, no Garm, and no Silver weapons ->
     * Vendor buys Chest Key (300G) + 1 Elixir (3,000G) leaving 2,200G, then Armory buys
     * both Silver Axe (1,000G) + Silver Lance (1,200G) leaving 0G. */
    {
        uint8_t inv[5] = { 0, 0, 0, 0, 0 };
        uint32_t gold = 5500u;
        int buys_v = 0, buys_a = 0;

        RunSimulatedShopSession(
            GRADO_CHAR_DUESSEL, 17, 1, &gold, 181u, 181u, 1, 15,
            inv, kCh16VendorItems, kCh16VendorPrices, 3, &buys_v);
        EXPECT(buys_v == 2);
        EXPECT(gold == 2200u);
        RunSimulatedShopSession(
            GRADO_CHAR_DUESSEL, 17, 0, &gold, 181u, 181u, 1, 15,
            inv, kCh16ArmoryItems, kCh16ArmoryPrices, 4, &buys_a);
        EXPECT(buys_a == 2);
        EXPECT(m10_armory_count_item(inv, ITEM_CHESTKEY) == 1);
        EXPECT(m10_armory_count_item(inv, ITEM_ELIXIR) == 1);
        EXPECT(m10_armory_count_item(inv, ITEM_AXE_SILVER) == 1);
        EXPECT(m10_armory_count_item(inv, ITEM_LANCE_SILVER) == 1);
        EXPECT(gold == 0u);
    }

    /* Case 4: Duessel already owns 2 Elixirs -> requests 0 Elixirs, buys nothing. */
    {
        uint8_t inv[5] = { ITEM_AXE_GARM, ITEM_AXE_SILVER, ITEM_LANCE_SILVER, ITEM_ELIXIR, ITEM_ELIXIR };
        uint32_t gold = 12000u;

        RunSimulatedShopSession(
            GRADO_CHAR_DUESSEL, 17, 1, &gold, 181u, 181u, 1, 15,
            inv, kCh16VendorItems, kCh16VendorPrices, 3, &buys);
        EXPECT(buys == 0);
        EXPECT(m10_armory_count_item(inv, ITEM_ELIXIR) == 2);
        EXPECT(gold == 12000u);
    }

    /* Case 5: Duessel starts with 0 Elixirs and only enough gold for 1 (3500G) -> buys 1, exits cleanly. */
    {
        uint8_t inv[5] = { ITEM_AXE_GARM, ITEM_AXE_SILVER, ITEM_LANCE_SILVER, 0, 0 };
        uint32_t gold = 3500u;

        RunSimulatedShopSession(
            GRADO_CHAR_DUESSEL, 17, 1, &gold, 181u, 181u, 1, 15,
            inv, kCh16VendorItems, kCh16VendorPrices, 3, &buys);
        EXPECT(buys == 1);
        EXPECT(m10_armory_count_item(inv, ITEM_ELIXIR) == 1);
        EXPECT(gold == 500u);
    }

    sArmoryShopPlanVerified = 1;
}

/* =========================================================================
 * Compiled EventScr Gold Reward & Transitive Double-Pay Regression (#657)
 * Executes all 38 real compiled GIVEITEMTOMAIN gold-reward scripts across
 * CH-01..CH-18X, verifying exact gold delta == popup total == expected gold,
 * exact popup count, replay idempotency (including post-ResetChapterFlags
 * replays and Prep-reload controls), and a transitive double-payment negative
 * control where an ASMC calls a helper that mutates partyGoldAmount before
 * GIVEITEMTOMAIN.
 * ========================================================================= */
static const EventScr * FindChapterLocEventScr(u8 chapterIndex, s8 x, s8 y)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(chapterIndex);
    const EventListScr * p;
    int guard = 0;

    EXPECT(grp != NULL && grp->locationBasedEvents != NULL);
    p = grp->locationBasedEvents;
    while (guard++ < 256)
    {
        u16 cmdId = (u16)(p[0] & 0xFFFFu);
        int wlen = EventListCmdWordLen(cmdId);
        if (cmdId == EVT_LIST_CMD_END)
            break;
        if (cmdId == EVT_LIST_CMD_LOCA || cmdId == EVT_LIST_CMD_VILL)
        {
            u32 arg = (u32)p[2];
            s8 ex = (s8)(arg & 0xFFu);
            s8 ey = (s8)((arg >> 8) & 0xFFu);
            if (ex == x && ey == y)
            {
                EXPECT(p[1] != 0 && (intptr_t)p[1] != EVENT_NOSCRIPT);
                return (const EventScr *)(uintptr_t)p[1];
            }
        }
        p += wlen;
    }
    FailTest("FindChapterLocEventScr: coordinate not found in locationBasedEvents", __LINE__);
    return NULL;
}

static const EventScr * FindChapterAreaEventScr(u8 chapterIndex, s8 x1, s8 y1, s8 x2, s8 y2)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(chapterIndex);
    const EventListScr * p;
    int guard = 0;

    EXPECT(grp != NULL && grp->miscBasedEvents != NULL);
    p = grp->miscBasedEvents;
    while (guard++ < 256)
    {
        u16 cmdId = (u16)(p[0] & 0xFFFFu);
        int wlen = EventListCmdWordLen(cmdId);
        if (cmdId == EVT_LIST_CMD_END)
            break;
        if (cmdId == EVT_LIST_CMD_AREA)
        {
            u32 arg = (u32)p[2];
            s8 ax1 = (s8)(arg & 0xFFu);
            s8 ay1 = (s8)((arg >> 8) & 0xFFu);
            s8 ax2 = (s8)((arg >> 16) & 0xFFu);
            s8 ay2 = (s8)((arg >> 24) & 0xFFu);
            if (ax1 == x1 && ay1 == y1 && ax2 == x2 && ay2 == y2)
            {
                EXPECT(p[1] != 0 && (intptr_t)p[1] != EVENT_NOSCRIPT);
                return (const EventScr *)(uintptr_t)p[1];
            }
        }
        p += wlen;
    }
    FailTest("FindChapterAreaEventScr: rect not found in miscBasedEvents", __LINE__);
    return NULL;
}

static void EnsureBlueUnitAlive(u8 charId)
{
    struct Unit * u = GetUnitFromCharId(charId);
    if (u == NULL)
    {
        struct UnitDefinition d;
        memset(&d, 0, sizeof(d));
        d.charIndex = charId;
        d.allegiance = FACTION_ID_BLUE;
        d.level = 1;
        u = LoadUnit(&d);
    }
    EXPECT(u != NULL && UNIT_FACTION(u) == FACTION_BLUE);
    u->state &= ~(US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE);
}

static int EvalCompiledGoldRewardRun(
    const EventScr * scr,
    u32 expectedGold,
    int expectedPopups,
    const int * menuActs,
    int menuCount,
    u32 * outDelta,
    int * outPopups,
    u32 * outPopupTotal)
{
    struct ExecTrace tr;
    u32 goldBefore = gPlaySt.partyGoldAmount;
    u32 delta;

    memset(&tr, 0, sizeof(tr));
    tr.mnc2Target = -1;
    if (menuActs != NULL && menuCount > 0)
        QueueMenus(menuActs, menuCount);
    else
        QueueMenus(NULL, 0);

    RunEventScr(scr, &tr);
    delta = gPlaySt.partyGoldAmount - goldBefore;
    if (outDelta != NULL) *outDelta = delta;
    if (outPopups != NULL) *outPopups = tr.goldPopupCount;
    if (outPopupTotal != NULL) *outPopupTotal = tr.goldPopupTotal;

    return (delta == expectedGold
            && tr.goldPopupCount == expectedPopups
            && tr.goldPopupTotal == expectedGold) ? 1 : 0;
}

static void VerifyCompiledGoldRewardOnceAndReplay(
    const char * label,
    const EventScr * scr,
    u32 expectedGold,
    int expectedPopups,
    const int * menuActs,
    int menuCount,
    int resetChapterFlagsBeforeReplay)
{
    u32 delta = 0u, popTotal = 0u;
    int popups = 0;
    u8 savedChapter = gPlaySt.chapterIndex;

    if (EvalCompiledGoldRewardRun(
        scr, expectedGold, expectedPopups, menuActs, menuCount,
        &delta, &popups, &popTotal) != 1)
    {
        fprintf(stderr, "M10 GOLD CONTRACT FIRST-RUN FAIL [%s]: expGold=%u gotDelta=%u expPop=%d gotPop=%d popTotal=%u\n",
                label, (unsigned)expectedGold, (unsigned)delta, expectedPopups, popups, (unsigned)popTotal);
        FailTest(label, __LINE__);
    }

    gPlaySt.chapterIndex = savedChapter;
    if (resetChapterFlagsBeforeReplay)
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));

    if (EvalCompiledGoldRewardRun(
        scr, 0u, 0, menuActs, menuCount,
        &delta, &popups, &popTotal) != 1)
    {
        fprintf(stderr, "M10 GOLD CONTRACT REPLAY FAIL [%s]: gotDelta=%u gotPop=%d popTotal=%u\n",
                label, (unsigned)delta, popups, (unsigned)popTotal);
        FailTest(label, __LINE__);
    }
}

static void SetupIsolatedChapterForGoldAudit(u8 chapterIndex)
{
    ResetCampaignStart();
    EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.partyGoldAmount = 1000u;
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(gActiveUnit != NULL && UNIT_FACTION(gActiveUnit) == FACTION_BLUE);
}

/* Negative control matching the exact transitive double-payment hazard:
 * the ASMC body has NO direct reference to gPlaySt.partyGoldAmount, instead
 * calling a helper with payGoldNow=TRUE before GIVEITEMTOMAIN credits again. */
static int NegCtrl_TransitiveDoublePayCore(int payGoldNow)
{
    int gold = 2000;
    if (payGoldNow)
        gPlaySt.partyGoldAmount += (u32)gold;
    return gold;
}

static void NegCtrl_TransitiveDoublePayAsmc(ProcPtr proc)
{
    int gold = NegCtrl_TransitiveDoublePayCore(TRUE);
    (void)proc;
    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

static CONST_DATA EventScr EventScr_NegCtrl_TransitiveDoublePay[] = {
    ASMC(NegCtrl_TransitiveDoublePayAsmc)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x1)
    ENDA
};

static void RunCompiledAllChaptersGoldRewardContract(void)
{
    int sitesVerified = 0;
    u32 delta = 0u, popTotal = 0u;
    int popups = 0;

    /* 1-2. CH-01: Village1 (+1000) & Village2 (+500) */
    SetupIsolatedChapterForGoldAudit(CHAPTER_L_1);
    VerifyCompiledGoldRewardOnceAndReplay("CH01_V1", FindChapterLocEventScr(CHAPTER_L_1, 5, 4), 1000u, 1, NULL, 0, 0);
    sitesVerified++;
    VerifyCompiledGoldRewardOnceAndReplay("CH01_V2", FindChapterLocEventScr(CHAPTER_L_1, 11, 7), 500u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 3-4. CH-02: OpeningStipend (+1500 + Prep-reload negative control) & Civic House (+500) */
    SetupIsolatedChapterForGoldAudit(CHAPTER_L_2);
    VerifyCompiledGoldRewardOnceAndReplay("CH02_OPEN", GetChapterEventDataPointer(CHAPTER_L_2)->beginningSceneEvents, 1500u, 1, NULL, 0, 0);
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    gPlaySt.chapterStateBits |= PLAY_FLAG_PREPSCREEN;
    EXPECT(EvalCompiledGoldRewardRun(
        GetChapterEventDataPointer(CHAPTER_L_2)->beginningSceneEvents, 0u, 0, NULL, 0,
        &delta, &popups, &popTotal) == 1);
    sitesVerified++;
    SetupIsolatedChapterForGoldAudit(CHAPTER_L_2);
    gPlaySt.faction = FACTION_BLUE;
    VerifyCompiledGoldRewardOnceAndReplay("CH02_CIVIC", FindChapterAreaEventScr(CHAPTER_L_2, 9, 5, 15, 8), 500u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 5. CH-03: Ending clear (+1500) */
    SetupIsolatedChapterForGoldAudit(CHAPTER_L_3);
    VerifyCompiledGoldRewardOnceAndReplay("CH03_END", GetChapterEventDataPointer(CHAPTER_L_3)->endingSceneEvents, 1500u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 6-8. CH-04: Village (+1000), House (+200), Chest (+800) */
    SetupIsolatedChapterForGoldAudit(CHAPTER_L_4);
    VerifyCompiledGoldRewardOnceAndReplay("CH04_VILLAGE", FindChapterLocEventScr(CHAPTER_L_4, 9, 5), 1000u, 1, NULL, 0, 0);
    sitesVerified++;
    VerifyCompiledGoldRewardOnceAndReplay("CH04_HOUSE", FindChapterLocEventScr(CHAPTER_L_4, 5, 10), 200u, 1, NULL, 0, 0);
    sitesVerified++;
    VerifyCompiledGoldRewardOnceAndReplay("CH04_CHEST", FindChapterLocEventScr(CHAPTER_L_4, 14, 3), 800u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 9-10. CH-05: Steward Village (+1000) & Gold Chest (+1500) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH05);
    VerifyCompiledGoldRewardOnceAndReplay("CH05_STEWARD", FindChapterLocEventScr(GRADO_CHAPTER_CH05, 3, 2), 1000u, 1, NULL, 0, 0);
    sitesVerified++;
    VerifyCompiledGoldRewardOnceAndReplay("CH05_CHEST", FindChapterLocEventScr(GRADO_CHAPTER_CH05, 13, 10), 1500u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 11. CH-05X: Chest (+1000) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH05X);
    VerifyCompiledGoldRewardOnceAndReplay("CH05X_CHEST", FindChapterLocEventScr(GRADO_CHAPTER_CH05X, 10, 9), 1000u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 12-13. CH-06: North Village (+1000) & Ending ChoiceRenais (FULL=+2000, LIMITED=+1000, DECLINE=0;
     * replay verified after ResetChapterFlags to prove persistent + arming guards!) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH06);
    VerifyCompiledGoldRewardOnceAndReplay("CH06_NORTH", FindChapterLocEventScr(GRADO_CHAPTER_CH06, 5, 2), 1000u, 1, NULL, 0, 0);
    sitesVerified++;
    {
        const int mFull[2] = { 0, 0 };
        const int mLim[2] = { 1, 0 };
        const int mDec[2] = { 2, 0 };
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH06);
        VerifyCompiledGoldRewardOnceAndReplay("CH06_END_FULL", GetChapterEventDataPointer(GRADO_CHAPTER_CH06)->endingSceneEvents, 2000u, 1, mFull, 2, 1);
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH06);
        VerifyCompiledGoldRewardOnceAndReplay("CH06_END_LIM", GetChapterEventDataPointer(GRADO_CHAPTER_CH06)->endingSceneEvents, 1000u, 1, mLim, 2, 1);
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH06);
        VerifyCompiledGoldRewardOnceAndReplay("CH06_END_DEC", GetChapterEventDataPointer(GRADO_CHAPTER_CH06)->endingSceneEvents, 0u, 0, mDec, 2, 1);
        sitesVerified++;
    }

    /* 14. CH-07: Ending clear (+2000) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH07);
    VerifyCompiledGoldRewardOnceAndReplay("CH07_END", GetChapterEventDataPointer(GRADO_CHAPTER_CH07)->endingSceneEvents, 2000u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 15-17. CH-08: Village (+800), Chest (+1000), Ending TaxPost (+2000) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH08);
    VerifyCompiledGoldRewardOnceAndReplay("CH08_VILLAGE", FindChapterLocEventScr(GRADO_CHAPTER_CH08, 10, 12), 800u, 1, NULL, 0, 0);
    sitesVerified++;
    VerifyCompiledGoldRewardOnceAndReplay("CH08_CHEST", FindChapterLocEventScr(GRADO_CHAPTER_CH08, 18, 5), 1000u, 1, NULL, 0, 0);
    sitesVerified++;
    {
        const int mSalt[2] = { 0, 0 };
        VerifyCompiledGoldRewardOnceAndReplay("CH08_END_TAX", GetChapterEventDataPointer(GRADO_CHAPTER_CH08)->endingSceneEvents, 2000u, 1, mSalt, 2, 0);
        sitesVerified++;
    }

    /* 18-19. CH-09: Village (+1000) & Relief Station (+500) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH09);
    VerifyCompiledGoldRewardOnceAndReplay("CH09_VILLAGE", FindChapterLocEventScr(GRADO_CHAPTER_CH09, 2, 3), 1000u, 1, NULL, 0, 0);
    sitesVerified++;
    VerifyCompiledGoldRewardOnceAndReplay("CH09_RELIEF", FindChapterLocEventScr(GRADO_CHAPTER_CH09, 19, 3), 500u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 20-21. CH-10: ChestGold (+1500) & Ending clear (+500) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH10);
    VerifyCompiledGoldRewardOnceAndReplay("CH10_CHEST", FindChapterLocEventScr(GRADO_CHAPTER_CH10, 16, 1), 1500u, 1, NULL, 0, 0);
    sitesVerified++;
    {
        const int mTruth[2] = { 0, 0 };
        VerifyCompiledGoldRewardOnceAndReplay("CH10_END", GetChapterEventDataPointer(GRADO_CHAPTER_CH10)->endingSceneEvents, 500u, 1, mTruth, 2, 0);
        sitesVerified++;
    }

    /* 22-23. CH-11: Opening PostPrepSubsidy (+1000 with RENAIS_FULL; 0 with RENAIS_LIMITED) & Ending clear (+2000) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH11);
    GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, GRADO_RENAIS_FULL);
    VerifyCompiledGoldRewardOnceAndReplay("CH11_OPEN_FULL", GetChapterEventDataPointer(GRADO_CHAPTER_CH11)->beginningSceneEvents, 1000u, 1, NULL, 0, 0);
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH11);
    GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, GRADO_RENAIS_LIMITED);
    VerifyCompiledGoldRewardOnceAndReplay("CH11_OPEN_LIM", GetChapterEventDataPointer(GRADO_CHAPTER_CH11)->beginningSceneEvents, 0u, 0, NULL, 0, 0);
    sitesVerified++;
    {
        const int mRation[2] = { 0, 0 };
        struct Unit * wagon;
        struct ExecTrace sub;
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH11);
        GradoCh11_InitOpeningState();
        wagon = GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON);
        EXPECT(wagon != NULL);
        wagon->xPos = 24; wagon->yPos = 8; gActiveUnit = wagon;
        BeginTrace(&sub); HostRunWaitEvents(); EndTrace();
        EXPECT(GradoCh11_IsGrainDelivered() == 1);
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        VerifyCompiledGoldRewardOnceAndReplay("CH11_END", GetChapterEventDataPointer(GRADO_CHAPTER_CH11)->endingSceneEvents, 2000u, 1, mRation, 2, 0);
        sitesVerified++;
    }

    /* 24-25. CH-12: ChestGold (+1500) & Ending clear (+1000) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH12);
    VerifyCompiledGoldRewardOnceAndReplay("CH12_CHEST", FindChapterLocEventScr(GRADO_CHAPTER_CH12, 21, 14), 1500u, 1, NULL, 0, 0);
    sitesVerified++;
    VerifyCompiledGoldRewardOnceAndReplay("CH12_END", GetChapterEventDataPointer(GRADO_CHAPTER_CH12)->endingSceneEvents, 1000u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 26-27. CH-13: Village (+1000) & Ending clear (+1000) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH13);
    VerifyCompiledGoldRewardOnceAndReplay("CH13_VILLAGE", FindChapterLocEventScr(GRADO_CHAPTER_CH13, 2, 2), 1000u, 1, NULL, 0, 0);
    sitesVerified++;
    {
        const int mWyv[2] = { 0, 0 };
        VerifyCompiledGoldRewardOnceAndReplay("CH13_END", GetChapterEventDataPointer(GRADO_CHAPTER_CH13)->endingSceneEvents, 1000u, 1, mWyv, 2, 0);
        sitesVerified++;
    }

    /* 28-29. CH-14: Village (+800) & Ending clear (+1700) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH14);
    VerifyCompiledGoldRewardOnceAndReplay("CH14_VILLAGE", FindChapterLocEventScr(GRADO_CHAPTER_CH14, 2, 15), 800u, 1, NULL, 0, 0);
    sitesVerified++;
    {
        const int mVil[2] = { 0, 0 };
        VerifyCompiledGoldRewardOnceAndReplay("CH14_END", GetChapterEventDataPointer(GRADO_CHAPTER_CH14)->endingSceneEvents, 1700u, 1, mVil, 2, 0);
        sitesVerified++;
    }

    /* 30-32. CH-15: ChestPhysic (+1200) & Ending (DualChoice FULL=+1500 + Clear=+800 => +2300/2 popups;
     * REFUSE => +800/1 popup; replay verified after ResetChapterFlags!) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH15);
    VerifyCompiledGoldRewardOnceAndReplay("CH15_CHEST", FindChapterLocEventScr(GRADO_CHAPTER_CH15, 20, 2), 1200u, 1, NULL, 0, 0);
    sitesVerified++;
    {
        const int mFullShare[4] = { 0, 0, 0, 0 };
        const int mRefuseDestroy[4] = { 2, 0, 2, 0 };
        struct Unit * envoy;
        extern CONST_DATA EventScr EventScr_GradoCh15_DualChoice[];

        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH15);
        EnsureBlueUnitAlive(GRADO_CHAR_NATASHA);
        EnsureBlueUnitAlive(GRADO_CHAR_KNOLL);
        GradoCh15_InitOpeningState();
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        EXPECT(envoy != NULL);
        envoy->xPos = 21; envoy->yPos = 7;
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        VerifyCompiledGoldRewardOnceAndReplay("CH15_END_FULL", GetChapterEventDataPointer(GRADO_CHAPTER_CH15)->endingSceneEvents, 2300u, 2, mFullShare, 4, 1);

        /* Also verify mid-chapter DualChoice (+1500, 1 popup) followed by Ending (+800 clear only, 1 popup). */
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH15);
        EnsureBlueUnitAlive(GRADO_CHAR_NATASHA);
        EnsureBlueUnitAlive(GRADO_CHAR_KNOLL);
        GradoCh15_InitOpeningState();
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        EXPECT(envoy != NULL);
        envoy->xPos = 21; envoy->yPos = 7;
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        VerifyCompiledGoldRewardOnceAndReplay("CH15_MID_DUAL_FULL", EventScr_GradoCh15_DualChoice, 1500u, 1, mFullShare, 4, 0);
        VerifyCompiledGoldRewardOnceAndReplay("CH15_END_AFTER_MID_DUAL", GetChapterEventDataPointer(GRADO_CHAPTER_CH15)->endingSceneEvents, 800u, 1, NULL, 0, 1);

        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH15);
        EnsureBlueUnitAlive(GRADO_CHAR_NATASHA);
        EnsureBlueUnitAlive(GRADO_CHAR_KNOLL);
        GradoCh15_InitOpeningState();
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        EXPECT(envoy != NULL);
        envoy->xPos = 21; envoy->yPos = 7;
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        VerifyCompiledGoldRewardOnceAndReplay("CH15_END_REFUSE", GetChapterEventDataPointer(GRADO_CHAPTER_CH15)->endingSceneEvents, 800u, 1, mRefuseDestroy, 4, 1);
        sitesVerified += 2; /* DualChoice GIVEITEMTOMAIN + Ending Clear GIVEITEMTOMAIN */
    }

    /* 33-35. CH-16: OpeningBonus (+500 with WYVERN_SHIELD + Prep-reload negative control),
     * ChestVault (+1500), Ending clear (+1500) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH16);
    GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, GRADO_WYVERN_SHIELD);
    VerifyCompiledGoldRewardOnceAndReplay("CH16_OPEN", GetChapterEventDataPointer(GRADO_CHAPTER_CH16)->beginningSceneEvents, 500u, 1, NULL, 0, 0);
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    gPlaySt.chapterStateBits |= PLAY_FLAG_PREPSCREEN;
    EXPECT(EvalCompiledGoldRewardRun(
        GetChapterEventDataPointer(GRADO_CHAPTER_CH16)->beginningSceneEvents, 0u, 0, NULL, 0,
        &delta, &popups, &popTotal) == 1);
    sitesVerified++;
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH16);
    VerifyCompiledGoldRewardOnceAndReplay("CH16_CHEST", FindChapterLocEventScr(GRADO_CHAPTER_CH16, 22, 14), 1500u, 1, NULL, 0, 0);
    sitesVerified++;
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH16);
    VerifyCompiledGoldRewardOnceAndReplay("CH16_END", GetChapterEventDataPointer(GRADO_CHAPTER_CH16)->endingSceneEvents, 1500u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 36. CH-17: ChestRelic (+3000) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH17);
    VerifyCompiledGoldRewardOnceAndReplay("CH17_CHEST", FindChapterLocEventScr(GRADO_CHAPTER_CH17, 22, 15), 3000u, 1, NULL, 0, 0);
    sitesVerified++;

    /* 37. CH-18: Ending clear (+2000) */
    {
        const int mDir[2] = { 0, 0 };
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH18);
        VerifyCompiledGoldRewardOnceAndReplay("CH18_END", GetChapterEventDataPointer(GRADO_CHAPTER_CH18)->endingSceneEvents, 2000u, 1, mDir, 2, 0);
        sitesVerified++;
    }

    /* 38. CH-18X: Chest (+1500) */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH18X);
    VerifyCompiledGoldRewardOnceAndReplay("CH18X_CHEST", FindChapterLocEventScr(GRADO_CHAPTER_CH18X, 12, 14), 1500u, 1, NULL, 0, 0);
    sitesVerified++;

    EXPECT(sitesVerified == 38);
    sCompiledGoldRewardPathsVerified = sitesVerified;

    /* Negative control: transitive double payment (ASMC -> helper(TRUE) + GIVEITEMTOMAIN)
     * MUST fail EvalCompiledGoldRewardRun with delta == 4000 != expected 2000 and delta != popupTotal. */
    SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH18);
    EXPECT(EvalCompiledGoldRewardRun(
        EventScr_NegCtrl_TransitiveDoublePay, 2000u, 1, NULL, 0,
        &delta, &popups, &popTotal) == 0);
    EXPECT(delta == 4000u);
    EXPECT(popups == 1);
    EXPECT(popTotal == 2000u);
    EXPECT(delta != popTotal);
    sTransitiveDoublePayNegControlPassed = 1;
}

/* =========================================================================
 * Compiled EventScr Mid-Map Enemy Camera/Cursor Focus Regression (#663)
 * Verifies all 6 mid-map enemy dialogue events across CH-00/01/03/04 emit
 * alive-guarded CAMERA_CAHR(pid) + CUMO_CHAR(pid) + CURE targeting the exact
 * speaking enemy BEFORE TEXTSHOW, and skip cleanly (0 camera/cursor/text, no
 * EVC_ERROR) when that enemy is dead or removed.
 * ========================================================================= */
static const EventScr * FindChapterTurnEventScr(u8 chapterIndex, int turn, int faction)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(chapterIndex);
    const EventListScr * p;
    int guard = 0;

    EXPECT(grp != NULL && grp->turnBasedEvents != NULL);
    p = grp->turnBasedEvents;
    while (guard++ < 128)
    {
        u16 cmdId = (u16)(p[0] & 0xFFFFu);
        int wlen = EventListCmdWordLen(cmdId);
        if (cmdId == EVT_LIST_CMD_END)
            break;
        if (cmdId == EVT_LIST_CMD_TURN)
        {
            u32 arg = (u32)p[2];
            int t = (int)(arg & 0xFFu);
            int fac = (int)((arg >> 16) & 0xFFFFu);
            if (t == turn && fac == faction)
            {
                EXPECT(p[1] != 0 && (intptr_t)p[1] != EVENT_NOSCRIPT);
                return (const EventScr *)(uintptr_t)p[1];
            }
        }
        p += wlen;
    }
    FailTest("FindChapterTurnEventScr: turn event not found", __LINE__);
    return NULL;
}

static const EventScr * FindChapterMiscAfevScr(u8 chapterIndex, u16 triggerFlag)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(chapterIndex);
    const EventListScr * p;
    int guard = 0;

    EXPECT(grp != NULL && grp->miscBasedEvents != NULL);
    p = grp->miscBasedEvents;
    while (guard++ < 128)
    {
        u16 cmdId = (u16)(p[0] & 0xFFFFu);
        int wlen = EventListCmdWordLen(cmdId);
        if (cmdId == EVT_LIST_CMD_END)
            break;
        if (cmdId == EVT_LIST_CMD_FLAG && (u32)p[2] == (u32)triggerFlag)
        {
            EXPECT(p[1] != 0 && (intptr_t)p[1] != EVENT_NOSCRIPT);
            return (const EventScr *)(uintptr_t)p[1];
        }
        p += wlen;
    }
    FailTest("FindChapterMiscAfevScr: AFEV event not found", __LINE__);
    return NULL;
}

static void EnsureRedEnemyAliveAt(u8 charId, s8 x, s8 y)
{
    struct Unit * u = GetUnitFromCharId(charId);
    if (u == NULL)
    {
        struct UnitDefinition d;
        memset(&d, 0, sizeof(d));
        d.charIndex = charId;
        d.allegiance = FACTION_ID_RED;
        d.level = 5;
        d.xPosition = x;
        d.yPosition = y;
        u = LoadUnit(&d);
    }
    EXPECT(u != NULL);
    u->xPos = x;
    u->yPos = y;
    u->curHP = u->maxHP > 0 ? u->maxHP : 20;
    u->state &= ~(US_DEAD | US_HIDDEN | US_NOT_DEPLOYED | US_UNAVAILABLE | US_RESCUED | US_BIT9);
    Grado_RefreshMapUnits();
}

static int EvalMidMapFocusSequence(const struct ExecTrace * tr, u8 speakerPid, u16 expectedMsg)
{
    if (tr == NULL || tr->focusStepCount != 5)
        return 0;
    return (tr->focusSteps[0].kind == FOCUS_OP_CAMERA_CHAR && tr->focusSteps[0].arg == speakerPid
            && tr->focusSteps[1].kind == FOCUS_OP_CURSOR_CHAR && tr->focusSteps[1].arg == speakerPid
            && tr->focusSteps[2].kind == FOCUS_OP_STALL && tr->focusSteps[2].arg == 45u
            && tr->focusSteps[3].kind == FOCUS_OP_CURSOR_END && tr->focusSteps[3].arg == 0u
            && tr->focusSteps[4].kind == FOCUS_OP_TEXT && tr->focusSteps[4].arg == expectedMsg) ? 1 : 0;
}

static CONST_DATA EventScr EventScr_NegCtrl_FocusMissingStall[] = {
    CAMERA_CAHR(GRADO_CHAR_CH01_RESIDUE_SOLDIER)
    CUMO_CHAR(GRADO_CHAR_CH01_RESIDUE_SOLDIER)
    CURE
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_OMEN_WISPER)
    TEXTEND
    REMA
    ENDA
};

static CONST_DATA EventScr EventScr_NegCtrl_FocusCureBeforeCursor[] = {
    CAMERA_CAHR(GRADO_CHAR_CH01_RESIDUE_SOLDIER)
    CURE
    CUMO_CHAR(GRADO_CHAR_CH01_RESIDUE_SOLDIER)
    STAL(45)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_OMEN_WISPER)
    TEXTEND
    REMA
    ENDA
};

static void VerifyMidMapEnemyFocusEvent(
    u8 chapterIndex,
    const EventScr * scr,
    u8 speakerPid,
    u16 expectedMsg,
    u16 turnNumber,
    int placeActiveNearSpeaker)
{
    struct ExecTrace tr;
    struct Unit * spk;

    /* 1. Alive positive control: exact ordered CAMERA_CAHR -> CUMO_CHAR -> STAL(45) -> CURE -> TEXTSHOW. */
    SetupIsolatedChapterForGoldAudit(chapterIndex);
    gPlaySt.config.controller = 1;
    gPlaySt.chapterTurnNumber = turnNumber;
    EnsureRedEnemyAliveAt(speakerPid, 13, 5);
    if (placeActiveNearSpeaker)
    {
        gActiveUnit->xPos = 11;
        gActiveUnit->yPos = 5;
    }
    memset(&tr, 0, sizeof(tr));
    tr.mnc2Target = -1;
    RunEventScr(scr, &tr);
    EXPECT(EvalMidMapFocusSequence(&tr, speakerPid, expectedMsg) == 1);
    EXPECT(CountTextShown(&tr, expectedMsg) == 1);

    /* 2. Dead/removed negative control: skips camera/cursor/stall/clear/text cleanly without EVC_ERROR! */
    SetupIsolatedChapterForGoldAudit(chapterIndex);
    gPlaySt.config.controller = 1;
    gPlaySt.chapterTurnNumber = turnNumber;
    EnsureRedEnemyAliveAt(speakerPid, 13, 5);
    spk = GetUnitFromCharId(speakerPid);
    EXPECT(spk != NULL);
    spk->curHP = 0;
    spk->state |= US_DEAD;
    if (placeActiveNearSpeaker)
    {
        gActiveUnit->xPos = 11;
        gActiveUnit->yPos = 5;
    }
    memset(&tr, 0, sizeof(tr));
    tr.mnc2Target = -1;
    RunEventScr(scr, &tr);
    EXPECT(tr.focusStepCount == 0);
    EXPECT(tr.textCount == 0);
}

static void RunCompiledMidMapEnemyFocusContract(void)
{
    int verified = 0;

    /* 1. CH-00 Turn 2 Reinforce Warn (Boss Raider, Normal/Hard Turn 2; Easy Turn 3) */
    VerifyMidMapEnemyFocusEvent(
        CHAPTER_L_PROLOGUE,
        FindChapterTurnEventScr(CHAPTER_L_PROLOGUE, 2, FACTION_BLUE),
        GRADO_CHAR_BOSS_CH00_RAIDER,
        GRADO_MSG_SCN_CH00_REINFORCE_WARN,
        2,
        0);
    verified++;

    /* 2. CH-00 Turn 4 Boss Aggro (Boss Raider) */
    VerifyMidMapEnemyFocusEvent(
        CHAPTER_L_PROLOGUE,
        FindChapterTurnEventScr(CHAPTER_L_PROLOGUE, 4, FACTION_RED),
        GRADO_CHAR_BOSS_CH00_RAIDER,
        GRADO_MSG_SCN_CH00_BOSS_AGGRO,
        4,
        0);
    verified++;

    /* 3. CH-01 PostAction Residue Omen (X6 Residue Soldier) */
    VerifyMidMapEnemyFocusEvent(
        CHAPTER_L_1,
        FindChapterMiscAfevScr(CHAPTER_L_1, 0),
        GRADO_CHAR_CH01_RESIDUE_SOLDIER,
        GRADO_MSG_SCN_CH01_OMEN_WISPER,
        1,
        1);
    verified++;

    /* 4. CH-01 Turn 5 Boss Aggro (Boss Garr) */
    VerifyMidMapEnemyFocusEvent(
        CHAPTER_L_1,
        FindChapterTurnEventScr(CHAPTER_L_1, 5, FACTION_RED),
        GRADO_CHAR_BOSS_CH01_GARR,
        GRADO_MSG_SCN_CH01_BOSS_AGGRO,
        5,
        0);
    verified++;

    /* 5. CH-03 Turn 2 Reinforce Warn (Baldric) */
    VerifyMidMapEnemyFocusEvent(
        CHAPTER_L_3,
        FindChapterTurnEventScr(CHAPTER_L_3, 2, FACTION_BLUE),
        GRADO_CHAR_BALDRIC,
        GRADO_MSG_SCN_CH03_REINFORCE_WARN,
        2,
        0);
    verified++;

    /* 6. CH-04 Turn 3 Boss Aggro (Boss Hagen) */
    VerifyMidMapEnemyFocusEvent(
        CHAPTER_L_4,
        FindChapterTurnEventScr(CHAPTER_L_4, 3, FACTION_RED),
        GRADO_CHAR_BOSS_CH04_HAGEN,
        GRADO_MSG_SCN_CH04_BOSS_AGGRO,
        3,
        0);
    verified++;

    EXPECT(verified == 6);
    sMidMapEnemyFocusEventsVerified = verified;

    /* Negative controls (r5066388690): missing STAL(45) and CURE before CUMO_CHAR MUST fail EvalMidMapFocusSequence. */
    {
        struct ExecTrace negTr;
        SetupIsolatedChapterForGoldAudit(CHAPTER_L_1);
        EnsureRedEnemyAliveAt(GRADO_CHAR_CH01_RESIDUE_SOLDIER, 13, 5);
        memset(&negTr, 0, sizeof(negTr));
        negTr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_FocusMissingStall, &negTr);
        EXPECT(EvalMidMapFocusSequence(&negTr, GRADO_CHAR_CH01_RESIDUE_SOLDIER, GRADO_MSG_SCN_CH01_OMEN_WISPER) == 0);

        memset(&negTr, 0, sizeof(negTr));
        negTr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_FocusCureBeforeCursor, &negTr);
        EXPECT(EvalMidMapFocusSequence(&negTr, GRADO_CHAR_CH01_RESIDUE_SOLDIER, GRADO_MSG_SCN_CH01_OMEN_WISPER) == 0);
    }
}

/* =========================================================================
 * Compiled ROMChapterData Destination-Tile Marker Regression (#681 / TC-GRADO-CHAPTER-DESTPOS-001)
 * Executes real providers/chapterdata.c:GetROMChapterStruct() and real
 * src/bmudisp.c:PutChapterMarkedTileIconOam() across all 22 Grado chapters:
 *   - All 12 non-destination chapters MUST hold destPosX == 0xFF, destPosY == 0
 *     and push 0 blinking OAM icons (no stray mark at tile (0, 0)).
 *   - All 10 destination chapters MUST push exactly 1 OAM icon (tileBase 0xC51)
 *     at their exact Seize / Escape / Temple / Banner coordinates.
 *   - Negative control: zero-initialized ROMChapterData (omitted .destPosX -> 0)
 *     reproduces the original bug by pushing 0xC51 at tile (0, 0).
 * ========================================================================= */
static void RunCompiledAllChaptersDestPosMarkerContract(void)
{
    static const struct {
        u8 ch;
        u8 expectX;
        u8 expectY;
    } kExpectedDestPos[22] = {
        { CHAPTER_L_PROLOGUE,     0xFF, 0 }, /* CH-00: Defeat boss */
        { CHAPTER_L_1,            0xFF, 0 }, /* CH-01: Rout all foes */
        { CHAPTER_L_2,              14, 1 }, /* CH-02: Seize(14, 1) */
        { CHAPTER_L_3,               8, 2 }, /* CH-03: North banner AREA(8, 2) */
        { CHAPTER_L_4,               0, 4 }, /* CH-04: Escape AREA(0, 3..5) */
        { GRADO_CHAPTER_CH05,       15, 5 }, /* CH-05: Seize(15, 5) */
        { GRADO_CHAPTER_CH05X,    0xFF, 0 }, /* CH-05X: Rout phantoms */
        { GRADO_CHAPTER_CH06,       22, 8 }, /* CH-06: Seize(22, 8) */
        { GRADO_CHAPTER_CH07,     0xFF, 0 }, /* CH-07: Defeat Delvin */
        { GRADO_CHAPTER_CH08,       15, 6 }, /* CH-08: Seize(15, 6) */
        { GRADO_CHAPTER_CH09,     0xFF, 0 }, /* CH-09: Defend camp */
        { GRADO_CHAPTER_CH10,     0xFF, 0 }, /* CH-10: Protect trial */
        { GRADO_CHAPTER_CH11,       24, 8 }, /* CH-11: Seize_(24, 8) */
        { GRADO_CHAPTER_CH12,     0xFF, 0 }, /* CH-12: Slay Shadow */
        { GRADO_CHAPTER_CH13,     0xFF, 0 }, /* CH-13: Rout all foes */
        { GRADO_CHAPTER_CH14,       22, 2 }, /* CH-14: Seize(22, 2) */
        { GRADO_CHAPTER_CH15,       21, 7 }, /* CH-15: Escort envoy -> temple Seize(21, 7) / AREA(20..22, 6..8) */
        { GRADO_CHAPTER_CH16,        1, 8 }, /* CH-16: Escape AREA(1, 6..10) */
        { GRADO_CHAPTER_CH17,     0xFF, 0 }, /* CH-17: Rout phantoms */
        { GRADO_CHAPTER_CH18,     0xFF, 0 }, /* CH-18: Defend Hall */
        { GRADO_CHAPTER_CH18X,    0xFF, 0 }, /* CH-18X: Find 5 scattered memories */
        { GRADO_CHAPTER_CHFINAL,  0xFF, 0 }, /* CH-FINAL: Seal Dream */
    };
    int i, y;
    int savedClock = sTestGameClock;

    ResetCampaignStart();
    sTestGameClock = 0; /* (GetGameClock() & 0x1F) < 0x14 -> visible blink phase */
    for (y = 0; y < 32; y++)
    {
        memset(sTestBmMapFogRows[y], 1, sizeof(sTestBmMapFogRows[y]));
        memset(sTestBmMapTerrainRows[y], TERRAIN_PLAINS, sizeof(sTestBmMapTerrainRows[y]));
    }

    /* Negative control: chapter slot 0x30 in zero-initialized gChapterDataTable has
     * destPosX == 0, destPosY == 0 (exact C omitted-field behavior) and pushes 0xC51 at (0,0). */
    gPlaySt.chapterIndex = 0x30;
    gBmSt.camera.x = 0;
    gBmSt.camera.y = 0;
    sMarkedTileOamPushCount = 0;
    sMarkedTileOamLastX = -1;
    sMarkedTileOamLastY = -1;
    sMarkedTileOamLastTileBase = -1;
    PutChapterMarkedTileIconOam();
    EXPECT(GetROMChapterStruct(0x30)->destPosX == 0);
    EXPECT(GetROMChapterStruct(0x30)->destPosY == 0);
    EXPECT(sMarkedTileOamPushCount == 1);
    EXPECT(sMarkedTileOamLastTileBase == 0xC51);
    EXPECT(sMarkedTileOamLastX == OAM1_X(0x200 + 4));
    EXPECT(sMarkedTileOamLastY == OAM0_Y(0x100 + 7));
    sChapterDestPosNegControlPassed = 1;

    /* Positive contract across all 22 Restoration of Grado chapters. */
    for (i = 0; i < 22; i++)
    {
        u8 ch = kExpectedDestPos[i].ch;
        u8 expectX = kExpectedDestPos[i].expectX;
        u8 expectY = kExpectedDestPos[i].expectY;
        const struct ROMChapterData * cd = GetROMChapterStruct(ch);
        int camX = 0, camY = 0;

        EXPECT(cd != NULL);
        EXPECT(cd->destPosX == expectX);
        EXPECT(cd->destPosY == expectY);

        if (expectX != 0xFF && expectX * 16 > DISPLAY_WIDTH - 16)
            camX = (expectX - 10) * 16;
        gPlaySt.chapterIndex = ch;
        gBmSt.camera.x = (s16)camX;
        gBmSt.camera.y = (s16)camY;
        sMarkedTileOamPushCount = 0;
        sMarkedTileOamLastX = -1;
        sMarkedTileOamLastY = -1;
        sMarkedTileOamLastTileBase = -1;

        PutChapterMarkedTileIconOam();

        if (expectX == 0xFF)
        {
            EXPECT(sMarkedTileOamPushCount == 0);
        }
        else
        {
            int px = expectX * 16 - camX;
            int py = expectY * 16 - camY;
            EXPECT(sMarkedTileOamPushCount == 1);
            EXPECT(sMarkedTileOamLastTileBase == 0xC51);
            EXPECT(sMarkedTileOamLastX == OAM1_X(0x200 + px + 4));
            EXPECT(sMarkedTileOamLastY == OAM0_Y(0x100 + py + 7));
        }
    }

    sTestGameClock = savedClock;
    sChapterDestPosMarkersVerified = 22;
}

/* =========================================================================
 * Compiled Defeat-Quote Coverage Regression (#687 / TC-GRADO-DEFEAT-QUOTES-001)
 * Executes real providers/data_battlequotes.c:gDefeatTalkList[] through
 * production CheckBattleDefeatTalk() and DisplayDefeatTalkForPid():
 *   - All 26 playable characters (Core 5 + Original 8 + Returning 13 including
 *     Neimi and Vanessa in CH-07) return CheckBattleDefeatTalk == 1 and emit a
 *     non-zero Huffman-decodable message across all 22 chapters; ONLY Amelia
 *     sets EVFLAG_GAMEOVER.
 *   - Named persuadable enemy officers with authored portraits (Kahn in CH-03,
 *     Oran in CH-07) emit their defeat quotes in their own chapters with
 *     flag == 0 (never setting EVFLAG_DEFEAT_BOSS or EVFLAG_GAMEOVER), and
 *     return 0 in unrelated chapters.
 *   - Unlisted PID (0xFE) returns CheckBattleDefeatTalk == 0 and dispatches
 *     zero messages/events.
 * ========================================================================= */
static void RunCompiledAllCharactersDefeatQuotesContract(void)
{
    struct ExecTrace tr;
    int ch, i;
    int verifiedPlayable = 0;

    for (ch = 0; ch < 22; ch++)
    {
        for (i = 0; i < 26; i++)
        {
            u8 pid = kPlayable26[i];
            const char * decoded;

            ResetCampaignStart();
            gPlaySt.chapterIndex = (u8)ch;
            gPlaySt.chapterModeIndex = CHAPTER_MODE_COMMON;
            EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
            EnsureBlueUnitAlive(pid);
            ClearFlag(EVFLAG_GAMEOVER);
            ClearFlag(EVFLAG_DEFEAT_BOSS);
            sGameOverEventCalled = 0;

            EXPECT(CheckBattleDefeatTalk(pid) == 1);
            BeginTrace(&tr);
            DisplayDefeatTalkForPid(pid);
            EndTrace();
            EXPECT(tr.textCount >= 1);
            EXPECT(tr.textShown[0] != 0);

            decoded = GetStringFromIndex(tr.textShown[0]);
            EXPECT(decoded != NULL && decoded[0] != '\0');

            if (pid == GRADO_CHAR_AMELIA)
            {
                EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 1);
            }
            else
            {
                EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
                EXPECT(CheckFlag(EVFLAG_DEFEAT_BOSS) == 0);
                EXPECT(sGameOverEventCalled == 0);
            }
            verifiedPlayable++;
        }
    }
    EXPECT(verifiedPlayable == 26 * 22);
    sDefeatTalkPlayableMatrixVerified = verifiedPlayable;

    /* Named persuadable enemy officers with authored portraits: Kahn (CH-03) and Oran (CH-07). */
    {
        const char * decoded;

        ResetCampaignStart();
        gPlaySt.chapterIndex = CHAPTER_L_3;
        gPlaySt.chapterModeIndex = CHAPTER_MODE_COMMON;
        EnsureRedEnemyAliveAt(GRADO_CHAR_NPC_CH03_KAHN, 3, 2);
        EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_NPC_CH03_KAHN) == 1);
        BeginTrace(&tr);
        DisplayDefeatTalkForPid(GRADO_CHAR_NPC_CH03_KAHN);
        EndTrace();
        EXPECT(tr.textCount == 1);
        EXPECT(tr.textShown[0] == GRADO_MSG_SCN_CH03_DEATH_KAHN);
        decoded = GetStringFromIndex(tr.textShown[0]);
        EXPECT(decoded != NULL && decoded[0] != '\0');
        EXPECT(CheckFlag(EVFLAG_DEFEAT_BOSS) == 0);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);

        /* Negative control: Kahn has no defeat quote in CH-07. */
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH07;
        EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_NPC_CH03_KAHN) == 0);

        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH07;
        gPlaySt.chapterModeIndex = CHAPTER_MODE_COMMON;
        EnsureRedEnemyAliveAt(GRADO_CHAR_NPC_CH07_ORAN, 6, 8);
        EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_NPC_CH07_ORAN) == 1);
        BeginTrace(&tr);
        DisplayDefeatTalkForPid(GRADO_CHAR_NPC_CH07_ORAN);
        EndTrace();
        EXPECT(tr.textCount == 1);
        EXPECT(tr.textShown[0] == GRADO_MSG_SCN_CH07_DEATH_ORAN);
        decoded = GetStringFromIndex(tr.textShown[0]);
        EXPECT(decoded != NULL && decoded[0] != '\0');
        EXPECT(CheckFlag(EVFLAG_DEFEAT_BOSS) == 0);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);

        /* Negative control: Oran has no defeat quote in CH-03. */
        gPlaySt.chapterIndex = CHAPTER_L_3;
        EXPECT(CheckBattleDefeatTalk(GRADO_CHAR_NPC_CH07_ORAN) == 0);
        sDefeatTalkNamedOfficersVerified = 2;

        /* Negative control: unlisted PID (0xFE) returns 0 and emits no battle quote. */
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH07;
        EXPECT(CheckBattleDefeatTalk(0xFE) == 0);
        BeginTrace(&tr);
        DisplayDefeatTalkForPid(0xFE);
        EndTrace();
        EXPECT(tr.textCount == 0);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
        sDefeatTalkNegControlPassed = 1;
    }
}

static int sReinforceWarnChecksVerified = 0;
static int sReinforceWarnNegControlsVerified = 0;

static int CountRedUnitsAlive(void)
{
    int i;
    int c = 0;

    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && (u->state & (US_DEAD | US_NOT_DEPLOYED)) == 0 && u->curHP > 0)
            c++;
    }
    return c;
}

/* =========================================================================
 * Issue #693 / TC-GRADO-REINFORCE-WARN-001:
 * Verify every reinforcement warning and summon announcement across all
 * Restoration of Grado chapters fires IF AND ONLY IF the corresponding
 * reinforcement/summon wave satisfies its exact spawn condition on the
 * immediately following wave turn (Easy / Normal / Hard, active vs
 * withdrawn/dead/absent commanders, and already-spawned replay suppression).
 * ========================================================================= */
static void RunCompiledAllChaptersReinforceWarnConsistencyContract(void)
{
    static const struct {
        const char * name;
        u8 controller;
        u8 stateBits;
        int isEasy;
        int isHard;
    } kModes[4] = {
        { "Easy",         0, 0,                  1, 0 },
        { "EasyTutorial", 0, PLAY_FLAG_TUTORIAL, 1, 0 },
        { "Normal",       1, 0,                  0, 0 },
        { "Hard",         1, PLAY_FLAG_HARD,     0, 1 },
    };
    static const struct {
        const char * label;
        u8 ch;
        void (*initFn)(void);
        u16 warnMsg;
        u16 omenMsg;
        enum GradoStateSymbol warnFlag;
        enum GradoStateSymbol omenFlag;
        int easyWarnTurn;    /* 0 = no warning / no reinforcement on Easy */
        int normWarnTurn;
        int easySpawnTurn;   /* 0 = no reinforcement on Easy */
        int normSpawnTurn;
    } kWarnChapters[8] = {
        { "CH-00", CHAPTER_L_PROLOGUE, GradoCh00_InitOpeningState, GRADO_MSG_SCN_CH00_REINFORCE_WARN, 0,
          GRADO_FLAG_CH00_WARN,  GRADO_FLAG_CH00_OMEN, 3, 2, 4, 3 },
        { "CH-01", CHAPTER_L_1,        GradoCh01_InitOpeningState, GRADO_MSG_SCN_CH01_REINFORCE_WARN, 0,
          GRADO_FLAG_CH01_WARN,  GRADO_FLAG_CH01_OMEN, 3, 2, 4, 3 },
        { "CH-03", CHAPTER_L_3,        GradoCh03_InitOpeningState, GRADO_MSG_SCN_CH03_REINFORCE_WARN, 0,
          GRADO_FLAG_CH03_WARN,  GRADO_FLAG_CH03_OMEN, 2, 2, 3, 3 },
        { "CH-04", CHAPTER_L_4,        GradoCh04_InitOpeningState, GRADO_MSG_SCN_CH04_REINFORCE_WARN, 0,
          GRADO_FLAG_CH04_WARN,  GRADO_FLAG_CH04_OMEN, 3, 2, 4, 3 },
        { "CH-05", GRADO_CHAPTER_CH05, GradoCh05_InitOpeningState, GRADO_MSG_SCN_CH05_REINFORCE_WARN, 0,
          GRADO_FLAG_CH05_RWARN, GRADO_FLAG_CH05_OMEN, 4, 3, 5, 4 },
        { "CH-06", GRADO_CHAPTER_CH06, GradoCh06_InitOpeningState, GRADO_MSG_SCN_CH06_REINFORCE_WARN,
          GRADO_MSG_SCN_CH06_OMEN_ECHO, GRADO_FLAG_CH06_WARN, GRADO_FLAG_CH06_OMEN, 0, 3, 0, 4 },
        { "CH-07", GRADO_CHAPTER_CH07, GradoCh07_InitOpeningState, GRADO_MSG_SCN_CH07_REINFORCE_WARN,
          GRADO_MSG_SCN_CH07_OMEN_GLORY, GRADO_FLAG_CH07_WARN, GRADO_FLAG_CH07_OMEN, 0, 3, 0, 4 },
        { "CH-08", GRADO_CHAPTER_CH08, GradoCh08_InitOpeningState, GRADO_MSG_SCN_CH08_REINFORCE_WARN,
          GRADO_MSG_SCN_CH08_OMEN_LEDGER, GRADO_FLAG_CH08_WARN, GRADO_FLAG_CH08_OMEN, 0, 3, 0, 4 },
    };
    int ci, mi;

    sReinforceWarnChecksVerified = 0;
    sReinforceWarnNegControlsVerified = 0;

    /* 1. Full 8-chapter x 4-difficulty turn-by-turn warning vs next-turn spawn bijection. */
    for (ci = 0; ci < (int)(sizeof(kWarnChapters) / sizeof(kWarnChapters[0])); ci++)
    {
        for (mi = 0; mi < 4; mi++)
        {
            int expectedWarnTurn = kModes[mi].isEasy ? kWarnChapters[ci].easyWarnTurn : kWarnChapters[ci].normWarnTurn;
            int expectedSpawnTurn = kModes[mi].isEasy ? kWarnChapters[ci].easySpawnTurn : kWarnChapters[ci].normSpawnTurn;
            int warnSeenTurn = 0;
            int warnCount = 0;
            int firstSpawnTurn = 0;
            int t;

            ResetCampaignStart();
            gPlaySt.chapterIndex = kWarnChapters[ci].ch;
            gPlaySt.config.controller = kModes[mi].controller;
            gPlaySt.chapterStateBits = kModes[mi].stateBits;
            EXPECT(Grado_IsEasyMode() == kModes[mi].isEasy);
            EXPECT(Grado_IsHardMode() == kModes[mi].isHard);
            kWarnChapters[ci].initFn();

            for (t = 1; t <= 7; t++)
            {
                struct ExecTrace trBlue;
                struct ExecTrace trRed;
                int redBefore;
                int redDelta;
                int warnedNow;
                u16 warnFlagVal = 0;

                /* Blue phase of turn t */
                gPlaySt.chapterTurnNumber = (u16)t;
                gPlaySt.faction = FACTION_BLUE;
                BeginTrace(&trBlue);
                HostRunPhaseSwitchEvents();
                EndTrace();

                warnedNow = CountTextShown(&trBlue, kWarnChapters[ci].warnMsg);
                if (warnedNow > 0)
                {
                    if (t != expectedWarnTurn)
                    {
                        fprintf(stderr,
                            "REINFORCE-WARN MISMATCH: %s (%s) showed warn msg 0x%04X on Turn %d Blue "
                            "(expected warnTurn=%d, spawnTurn=%d)\n",
                            kWarnChapters[ci].label, kModes[mi].name,
                            (unsigned)kWarnChapters[ci].warnMsg, t,
                            expectedWarnTurn, expectedSpawnTurn);
                    }
                    EXPECT(warnedNow == 1);
                    EXPECT(t == expectedWarnTurn);
                    warnSeenTurn = t;
                    warnCount += warnedNow;
                }
                else if (t == expectedWarnTurn)
                {
                    fprintf(stderr,
                        "REINFORCE-WARN MISSING: %s (%s) missed warn msg 0x%04X on Turn %d Blue\n",
                        kWarnChapters[ci].label, kModes[mi].name,
                        (unsigned)kWarnChapters[ci].warnMsg, t);
                    EXPECT(warnedNow == 1);
                }

                /* Chapter omen on Turn 3 Blue in CH-06/CH-07/CH-08 must remain intact across all modes. */
                if (kWarnChapters[ci].omenMsg != 0 && t == 3)
                {
                    u16 omenVal = 0;
                    EXPECT(CountTextShown(&trBlue, kWarnChapters[ci].omenMsg) == 1);
                    EXPECT(GradoState_ReadSymbol(kWarnChapters[ci].omenFlag, kWarnChapters[ci].ch, &omenVal)
                           == GRADO_STATE_VALUE_VALID && omenVal == 1);
                }

                /* Warning flag matches whether warning has occurred yet. */
                GradoState_ReadSymbol(kWarnChapters[ci].warnFlag, kWarnChapters[ci].ch, &warnFlagVal);
                if (expectedWarnTurn == 0 || t < expectedWarnTurn)
                    EXPECT(warnFlagVal == 0);
                else
                    EXPECT(warnFlagVal == 1);

                /* Red phase of turn t */
                redBefore = CountRedUnitsAlive();
                gPlaySt.chapterTurnNumber = (u16)t;
                gPlaySt.faction = FACTION_RED;
                BeginTrace(&trRed);
                HostRunPhaseSwitchEvents();
                EndTrace();
                redDelta = CountRedUnitsAlive() - redBefore;

                if (redDelta > 0 && firstSpawnTurn == 0)
                    firstSpawnTurn = t;
                if (expectedSpawnTurn == 0)
                    EXPECT(redDelta == 0);
                else if (t == expectedSpawnTurn)
                    EXPECT(redDelta > 0);
                else if (t < expectedSpawnTurn)
                    EXPECT(redDelta == 0);
            }

            if (expectedWarnTurn == 0)
            {
                EXPECT(warnCount == 0 && warnSeenTurn == 0 && firstSpawnTurn == 0);
            }
            else
            {
                EXPECT(warnCount == 1);
                EXPECT(warnSeenTurn == expectedWarnTurn);
                EXPECT(firstSpawnTurn == expectedSpawnTurn);
                EXPECT(firstSpawnTurn == warnSeenTurn + 1);
            }
            sReinforceWarnChecksVerified++;
        }
    }

    /* 2. Negative controls: withdrawn/dead/absent commander or already-spawned wave suppresses
     *    warning dialogue AND warning flag, while preserving CH-06/07/08 Turn 3 narrative Omens. */
    {
        struct ExecTrace tr;
        struct Unit * u;
        u16 val = 0;
        int redBefore;

        /* 2a. CH-00: Raider dead/cleared before warning turn -> no warning AND GRADO_FLAG_CH00_WARN == 0. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
        gPlaySt.config.controller = 1;
        GradoCh00_InitOpeningState();
        u = GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER);
        EXPECT(u != NULL);
        ClearUnit(u);
        gPlaySt.chapterTurnNumber = 2;
        gPlaySt.faction = FACTION_BLUE;
        BeginTrace(&tr);
        HostRunPhaseSwitchEvents();
        EndTrace();
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH00_REINFORCE_WARN) == 0);
        val = 0;
        GradoState_ReadSymbol(GRADO_FLAG_CH00_WARN, CHAPTER_L_PROLOGUE, &val);
        EXPECT(val == 0);
        sReinforceWarnNegControlsVerified++;

        /* 2b. CH-03: Baldric withdrawn or cleared without EVFLAG_TMP(19) -> no warning, no flag, 0 spawns. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = CHAPTER_L_3;
        gPlaySt.config.controller = 1;
        GradoCh03_InitOpeningState();
        GradoCh03_WithdrawBaldric();
        gPlaySt.chapterTurnNumber = 2;
        gPlaySt.faction = FACTION_BLUE;
        BeginTrace(&tr);
        HostRunPhaseSwitchEvents();
        EndTrace();
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH03_REINFORCE_WARN) == 0);
        val = 0;
        GradoState_ReadSymbol(GRADO_FLAG_CH03_WARN, CHAPTER_L_3, &val);
        EXPECT(val == 0);
        redBefore = CountRedUnitsAlive();
        gPlaySt.chapterTurnNumber = 3;
        gPlaySt.faction = FACTION_RED;
        BeginTrace(&tr);
        HostRunPhaseSwitchEvents();
        EndTrace();
        EXPECT(CountRedUnitsAlive() == redBefore);
        sReinforceWarnNegControlsVerified++;

        /* 2c. CH-06: Wave already flagged (EVFLAG_TMP(22)) before Turn 3 -> Omen plays, no warn, 0 spawns. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH06;
        gPlaySt.config.controller = 1;
        GradoCh06_InitOpeningState();
        SetFlag(EVFLAG_TMP(22));
        gPlaySt.chapterTurnNumber = 3;
        gPlaySt.faction = FACTION_BLUE;
        BeginTrace(&tr);
        HostRunPhaseSwitchEvents();
        EndTrace();
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH06_OMEN_ECHO) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH06_REINFORCE_WARN) == 0);
        val = 0;
        GradoState_ReadSymbol(GRADO_FLAG_CH06_WARN, GRADO_CHAPTER_CH06, &val);
        EXPECT(val == 0);
        redBefore = CountRedUnitsAlive();
        gPlaySt.chapterTurnNumber = 4;
        gPlaySt.faction = FACTION_RED;
        BeginTrace(&tr);
        HostRunPhaseSwitchEvents();
        EndTrace();
        EXPECT(CountRedUnitsAlive() == redBefore);
        sReinforceWarnNegControlsVerified++;

        /* 2d. CH-07: Baldric withdrawn (EVFLAG_TMP(19)) AND Baldric dead without flag -> Omen plays, no warn, 0 spawns. */
        {
            int variant;
            for (variant = 0; variant < 2; variant++)
            {
                ResetCampaignStart();
                gPlaySt.chapterIndex = GRADO_CHAPTER_CH07;
                gPlaySt.config.controller = 1;
                GradoCh07_InitOpeningState();
                if (variant == 0)
                {
                    GradoCh07_WithdrawBaldric();
                }
                else
                {
                    u = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
                    EXPECT(u != NULL);
                    u->curHP = 0;
                    u->state |= US_DEAD;
                }
                gPlaySt.chapterTurnNumber = 3;
                gPlaySt.faction = FACTION_BLUE;
                BeginTrace(&tr);
                HostRunPhaseSwitchEvents();
                EndTrace();
                EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH07_OMEN_GLORY) == 1);
                EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH07_REINFORCE_WARN) == 0);
                val = 0;
                GradoState_ReadSymbol(GRADO_FLAG_CH07_WARN, GRADO_CHAPTER_CH07, &val);
                EXPECT(val == 0);
                redBefore = CountRedUnitsAlive();
                gPlaySt.chapterTurnNumber = 4;
                gPlaySt.faction = FACTION_RED;
                BeginTrace(&tr);
                HostRunPhaseSwitchEvents();
                EndTrace();
                EXPECT(CountRedUnitsAlive() == redBefore);
                sReinforceWarnNegControlsVerified++;
            }
        }

        /* 2e. CH-08 (reported chapter): Krahl withdrawn (EVFLAG_TMP(19)) AND Krahl dead without flag
         *     -> Omen plays, no warn, GRADO_FLAG_CH08_WARN == 0, 0 Turn 4 spawns. */
        {
            int variant;
            for (variant = 0; variant < 2; variant++)
            {
                ResetCampaignStart();
                gPlaySt.chapterIndex = GRADO_CHAPTER_CH08;
                gPlaySt.config.controller = 1;
                GradoCh08_InitOpeningState();
                if (variant == 0)
                {
                    GradoCh08_WithdrawKrahl();
                }
                else
                {
                    u = GetUnitFromCharId(GRADO_CHAR_KRAHL);
                    EXPECT(u != NULL);
                    u->curHP = 0;
                    u->state |= US_DEAD;
                }
                gPlaySt.chapterTurnNumber = 3;
                gPlaySt.faction = FACTION_BLUE;
                BeginTrace(&tr);
                HostRunPhaseSwitchEvents();
                EndTrace();
                EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH08_OMEN_LEDGER) == 1);
                EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH08_REINFORCE_WARN) == 0);
                val = 0;
                GradoState_ReadSymbol(GRADO_FLAG_CH08_WARN, GRADO_CHAPTER_CH08, &val);
                EXPECT(val == 0);
                redBefore = CountRedUnitsAlive();
                gPlaySt.chapterTurnNumber = 4;
                gPlaySt.faction = FACTION_RED;
                BeginTrace(&tr);
                HostRunPhaseSwitchEvents();
                EndTrace();
                EXPECT(CountRedUnitsAlive() == redBefore);
                sReinforceWarnNegControlsVerified++;
            }
        }

        /* 2f. CH-12: Turn 3 summon announcement plays iff Turn 3 actually spawns phantoms. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH12;
        gPlaySt.config.controller = 1;
        GradoCh12_InitOpeningState();
        redBefore = CountRedUnitsAlive();
        gPlaySt.chapterTurnNumber = 3;
        gPlaySt.faction = FACTION_RED;
        BeginTrace(&tr);
        HostRunPhaseSwitchEvents();
        EndTrace();
        EXPECT(CountRedUnitsAlive() == redBefore + 3);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH12_SUMMON_WAVE) == 1);
        sReinforceWarnChecksVerified++;

        /* Replay of CH-12 Turn 3 after EVFLAG_TMP(22) set -> 0 spawns, NO announcement. */
        redBefore = CountRedUnitsAlive();
        BeginTrace(&tr);
        HostRunPhaseSwitchEvents();
        EndTrace();
        EXPECT(CountRedUnitsAlive() == redBefore);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH12_SUMMON_WAVE) == 0);
        sReinforceWarnNegControlsVerified++;

        /* CH-12 Boss NewLyon dead before Turn 3 -> 0 spawns, NO announcement, CH12_WARN == 0. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH12;
        gPlaySt.config.controller = 1;
        GradoCh12_InitOpeningState();
        u = GetUnitFromCharId(GRADO_CHAR_BOSS_NEWLYON);
        EXPECT(u != NULL);
        u->curHP = 0;
        u->state |= US_DEAD;
        redBefore = CountRedUnitsAlive();
        gPlaySt.chapterTurnNumber = 3;
        gPlaySt.faction = FACTION_RED;
        BeginTrace(&tr);
        HostRunPhaseSwitchEvents();
        EndTrace();
        EXPECT(CountRedUnitsAlive() == redBefore);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH12_SUMMON_WAVE) == 0);
        val = 0;
        GradoState_ReadSymbol(GRADO_FLAG_CH12_WARN, GRADO_CHAPTER_CH12, &val);
        EXPECT(val == 0);
        sReinforceWarnNegControlsVerified++;

        /* 2g. CH-12 zero-load regression (r5098765862): when no free walkable tile exists
         *     within radius 4 of (8,3)/(10,3), Grado_LoadUnitsSafe returns 0 -> EVT_SLOT_C == 0,
         *     no EVFLAG_TMP(22) / GRADO_FLAG_CH12_WARN, and NO SUMMON_WAVE announcement;
         *     once walkable terrain is restored, Turn 3 loads 2 phantoms & announces cleanly. */
        {
            int y;
            ResetCampaignStart();
            gPlaySt.chapterIndex = GRADO_CHAPTER_CH12;
            gPlaySt.config.controller = 1;
            GradoCh12_InitOpeningState();
            for (y = 0; y < 32; y++)
                memset(sTestBmMapTerrainRows[y], TERRAIN_NONE, sizeof(sTestBmMapTerrainRows[y]));
            redBefore = CountRedUnitsAlive();
            gPlaySt.chapterTurnNumber = 3;
            gPlaySt.faction = FACTION_RED;
            BeginTrace(&tr);
            HostRunPhaseSwitchEvents();
            EndTrace();
            EXPECT(CountRedUnitsAlive() == redBefore);
            EXPECT(gEventSlots[EVT_SLOT_C] == 0);
            EXPECT(!CheckFlag(EVFLAG_TMP(22)));
            EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH12_SUMMON_WAVE) == 0);
            val = 0;
            GradoState_ReadSymbol(GRADO_FLAG_CH12_WARN, GRADO_CHAPTER_CH12, &val);
            EXPECT(val == 0);
            sReinforceWarnNegControlsVerified++;

            for (y = 0; y < 32; y++)
                memset(sTestBmMapTerrainRows[y], TERRAIN_PLAINS, sizeof(sTestBmMapTerrainRows[y]));
            BeginTrace(&tr);
            HostRunPhaseSwitchEvents();
            EndTrace();
            EXPECT(CountRedUnitsAlive() == redBefore + 3);
            EXPECT(CheckFlag(EVFLAG_TMP(22)));
            EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH12_SUMMON_WAVE) == 1);
            val = 0;
            GradoState_ReadSymbol(GRADO_FLAG_CH12_WARN, GRADO_CHAPTER_CH12, &val);
            EXPECT(val == 1);

            /* Direct Turn 6 check (no TEXTEND after ASMC): zero-load -> slot C == 0; restored -> slot C == 1. */
            for (y = 0; y < 32; y++)
                memset(sTestBmMapTerrainRows[y], TERRAIN_NONE, sizeof(sTestBmMapTerrainRows[y]));
            GradoCh12_SummonPhantomWave(6);
            EXPECT(gEventSlots[EVT_SLOT_C] == 0 && !CheckFlag(EVFLAG_TMP(23)));
            for (y = 0; y < 32; y++)
                memset(sTestBmMapTerrainRows[y], TERRAIN_PLAINS, sizeof(sTestBmMapTerrainRows[y]));
            GradoCh12_SummonPhantomWave(6);
            EXPECT(gEventSlots[EVT_SLOT_C] == 1 && CheckFlag(EVFLAG_TMP(23)));
            EXPECT(CountRedUnitsAlive() == redBefore + 6);
        }

        /* 2h. CH-00 & CH-01 shared eligibility regression (r5098765806):
         *     - Direct call with chapterTurnNumber == 0 spawns on Normal and does NOT spawn on Easy.
         *     - Early Normal turnNumber == 2 spawns 0.
         *     - Unconsumed Normal Wave 1 on Turn 3 Blue -> Turn 4 Red warns on Turn 3 Blue
         *       AND spawns on Turn 4 Red consistently through the single shared predicate. */
        {
            static const struct {
                u8 ch;
                void (*initFn)(void);
                void (*spawnW1Fn)(void);
                u16 warnMsg;
                enum GradoStateSymbol warnFlag;
                u16 waveFlag;
            } kSharedW1[2] = {
                { CHAPTER_L_PROLOGUE, GradoCh00_InitOpeningState, GradoCh00_SpawnReinforceWave1,
                  GRADO_MSG_SCN_CH00_REINFORCE_WARN, GRADO_FLAG_CH00_WARN, EVFLAG_TMP(11) },
                { CHAPTER_L_1,        GradoCh01_InitOpeningState, GradoCh01_SpawnReinforceWave1,
                  GRADO_MSG_SCN_CH01_REINFORCE_WARN, GRADO_FLAG_CH01_WARN, EVFLAG_TMP(17) },
            };
            int k;
            for (k = 0; k < 2; k++)
            {
                /* Direct-call turn 0: Easy blocked, Normal allowed. */
                ResetCampaignStart();
                gPlaySt.chapterIndex = kSharedW1[k].ch;
                gPlaySt.config.controller = 0;
                gPlaySt.chapterTurnNumber = 0;
                kSharedW1[k].initFn();
                redBefore = CountRedUnitsAlive();
                kSharedW1[k].spawnW1Fn();
                EXPECT(CountRedUnitsAlive() == redBefore);
                EXPECT(!CheckFlag(kSharedW1[k].waveFlag));

                /* Early Normal Turn 2: blocked. */
                gPlaySt.config.controller = 1;
                gPlaySt.chapterTurnNumber = 2;
                kSharedW1[k].spawnW1Fn();
                EXPECT(CountRedUnitsAlive() == redBefore);
                EXPECT(!CheckFlag(kSharedW1[k].waveFlag));
                sReinforceWarnNegControlsVerified++;

                /* Direct-call turn 0 on Normal: spawns and sets wave flag. */
                gPlaySt.chapterTurnNumber = 0;
                kSharedW1[k].spawnW1Fn();
                EXPECT(CountRedUnitsAlive() > redBefore);
                EXPECT(CheckFlag(kSharedW1[k].waveFlag));

                /* Unconsumed Normal Wave 1 reaching Turn 3 Blue -> Turn 4 Red: both warn & spawn agree. */
                ResetCampaignStart();
                gPlaySt.chapterIndex = kSharedW1[k].ch;
                gPlaySt.config.controller = 1;
                kSharedW1[k].initFn();
                gPlaySt.chapterTurnNumber = 3;
                gPlaySt.faction = FACTION_BLUE;
                BeginTrace(&tr);
                HostRunPhaseSwitchEvents();
                EndTrace();
                EXPECT(CountTextShown(&tr, kSharedW1[k].warnMsg) == 1);
                val = 0;
                EXPECT(GradoState_ReadSymbol(kSharedW1[k].warnFlag, kSharedW1[k].ch, &val)
                       == GRADO_STATE_VALUE_VALID && val == 1);

                redBefore = CountRedUnitsAlive();
                gPlaySt.chapterTurnNumber = 4;
                gPlaySt.faction = FACTION_RED;
                BeginTrace(&tr);
                HostRunPhaseSwitchEvents();
                EndTrace();
                EXPECT(CountRedUnitsAlive() > redBefore);
                EXPECT(CheckFlag(kSharedW1[k].waveFlag));
                sReinforceWarnChecksVerified++;
            }
        }
    }
}

static int sReturningJoinChaptersVerified = 0;
static int sReturningJoinSkipChaptersVerified = 0;
static int sReturningJoinAlliesVerified = 0;
static int sReturningJoinNegControlsPassed = 0;

static void NegCtrl_SkipDisabledSpawnFranz(ProcPtr proc)
{
    static const struct UnitDefinition kFranz[] = {
        { .charIndex = GRADO_CHAR_FRANZ, .classIndex = CLASS_CAVALIER, .allegiance = FACTION_ID_BLUE, .level = 6, .xPosition = 3, .yPosition = 5 },
        { 0 },
    };
    (void)proc;
    LoadUnits(kFranz);
}

static CONST_DATA EventScr EventScr_NegCtrl_SkipBrokenJoin[] = {
    ASMC2(NegCtrl_SkipDisabledSpawnFranz)
    CALL(EventScr_CommonPrep)
    ENDA
};

static int CountBlueUnitsWithCharId(u8 charId)
{
    int i, count = 0;

    for (i = 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && u->pCharacterData->number == charId)
            count++;
    }
    return count;
}

static int TraceHasMsgBeforePrep(const struct ExecTrace * tr, u16 msgId)
{
    int i;
    int limit = (tr->prepHit > 0) ? tr->textCountBeforePrep : tr->textCount;

    for (i = 0; i < limit; i++)
        if (tr->textShown[i] == msgId)
            return 1;
    return 0;
}

static int TraceHasFocusOnCharBeforePrep(const struct ExecTrace * tr, u8 charId)
{
    int i;
    int limit = (tr->prepHit > 0) ? tr->focusCountBeforePrep : tr->focusStepCount;

    for (i = 0; i + 3 < limit; i++)
    {
        if (tr->focusSteps[i].kind == FOCUS_OP_CAMERA_CHAR && tr->focusSteps[i].arg == charId
            && tr->focusSteps[i + 1].kind == FOCUS_OP_CURSOR_CHAR && tr->focusSteps[i + 1].arg == charId
            && tr->focusSteps[i + 2].kind == FOCUS_OP_STALL && tr->focusSteps[i + 2].arg == 45
            && tr->focusSteps[i + 3].kind == FOCUS_OP_CURSOR_END)
            return 1;
    }
    return 0;
}

static const EventScr * FindChapterCharEventScr(u8 chapterIndex, u8 targetPid)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(chapterIndex);
    const EventListScr * p;
    int guard = 0;

    EXPECT(grp != NULL && grp->characterBasedEvents != NULL);
    p = grp->characterBasedEvents;
    while (guard++ < 128)
    {
        u16 cmdId = (u16)(p[0] & 0xFFFFu);
        int wlen = EventListCmdWordLen(cmdId);
        if (cmdId == EVT_LIST_CMD_END)
            break;
        if (cmdId == EVT_LIST_CMD_CHAR)
        {
            u32 arg = (u32)p[2];
            u8 pidB = (u8)((arg >> 8) & 0xFFu);
            if (pidB == targetPid)
            {
                EXPECT(p[1] != 0 && (intptr_t)p[1] != EVENT_NOSCRIPT);
                return (const EventScr *)(uintptr_t)p[1];
            }
        }
        p += wlen;
    }
    FailTest("FindChapterCharEventScr: targetPid not found in characterBasedEvents", __LINE__);
    return NULL;
}

/* =========================================================================
 * TC-GRADO-RETURNING-JOIN-001 (#691): Pre-Prep Join Scenes for All 13 Returning FE8 Allies
 * Exercises REAL compiled beginningSceneEvents for CH-06, CH-08, CH-09, CH-12,
 * CH-13, and CH-15 (plus EventScr_GradoCh09_TalkArtur), verifying:
 *   - All 12 auto-joining returning allies spawn via LOAD1 + ENUN with MUSS(SONG_COMRADES)/MURE,
 *     alive-guarded CAMERA_CAHR/CUMO_CHAR/STAL(45)/CURE, join conversations, and centered
 *     UI-NOTICE-* join boxes strictly BEFORE CALL(EventScr_CommonPrep);
 *   - CH-09 keeps Artur FACTION_GREEN until Turn-1 Talk, spotlights Artur before Prep Screen,
 *     and plays MUSS(SONG_COMRADES) + UI-NOTICE-SCN-CH09-TALK-ARTUR upon Talk recruitment;
 *   - Prep-screen save/reload replay is idempotent (zero duplicate Blue units, preserved stats/ranks);
 *   - Retired-veteran branches (Knoll in CH-12, Cormag in CH-13) omit retired lines without
 *     dropping the new returning allies' join scene;
 *   - Negative controls: dead leader units skip CAMERA_CAHR/CUMO_CHAR without EVC_ERROR.
 * ========================================================================= */
static void RunCompiledReturningJoinScenesContract(void)
{
    struct ExecTrace tr;
    const char * decoded;
    int i;

    sReturningJoinChaptersVerified = 0;
    sReturningJoinSkipChaptersVerified = 0;
    sReturningJoinAlliesVerified = 0;
    sReturningJoinNegControlsPassed = 0;

    /* 1. CH-06: Franz, Vanessa, Neimi, Colm (4 returning allies) */
    {
        static const u8 kCh06Join[4] = {
            GRADO_CHAR_FRANZ, GRADO_CHAR_VANESSA, GRADO_CHAR_NEIMI, GRADO_CHAR_COLM,
        };
        struct Unit * franz;

        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH06;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        for (i = 0; i < 4; i++)
            EXPECT(GetUnitFromCharId(kCh06Join[i]) == NULL);

        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH06)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(tr.load1BeforePrep == 1 && tr.load1SilentSkipCount == 0);
        EXPECT(tr.mussBeforePrep == 0 && tr.mureBeforePrep == 0 && tr.muscBeforePrep == 3);
        EXPECT(TraceHasFocusOnCharBeforePrep(&tr, GRADO_CHAR_FRANZ));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH06_OPEN_01_TALK));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH06_JOIN_ENVOYS));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_UI_NOTICE_CH06_JOIN_ENVOYS));
        decoded = GetStringFromIndex(GRADO_MSG_SCN_CH06_JOIN_ENVOYS);
        EXPECT(decoded != NULL && decoded[0] != '\0');
        decoded = GetStringFromIndex(GRADO_MSG_UI_NOTICE_CH06_JOIN_ENVOYS);
        EXPECT(decoded != NULL && decoded[0] != '\0');
        for (i = 0; i < 4; i++)
        {
            struct Unit * u = GetUnitFromCharId(kCh06Join[i]);
            EXPECT(u != NULL && UNIT_FACTION(u) == FACTION_BLUE && (u->state & US_DEAD) == 0);
            EXPECT(CountBlueUnitsWithCharId(kCh06Join[i]) == 1);
        }

        /* START-skip pass strictly before EventScr_CommonPrep (post-Prep InitOpeningState cannot mask!). */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH06;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.simulateSkip = 1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH06)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1 && tr.load1BeforePrep == 1 && tr.load1SilentSkipCount == 1);
        EXPECT(tr.textCountBeforePrep == 0 && tr.mussBeforePrep == 0 && tr.muscBeforePrep == 0 && tr.focusCountBeforePrep == 0);
        for (i = 0; i < 4; i++)
        {
            struct Unit * u = GetUnitFromCharId(kCh06Join[i]);
            EXPECT(u != NULL && UNIT_FACTION(u) == FACTION_BLUE && (u->state & US_DEAD) == 0);
            EXPECT(CountBlueUnitsWithCharId(kCh06Join[i]) == 1);
        }
        sReturningJoinSkipChaptersVerified++;

        /* Prep-screen save/reload idempotency: mutate Franz HP & replay opening with PLAY_FLAG_PREPSCREEN. */
        franz = GetUnitFromCharId(GRADO_CHAR_FRANZ);
        franz->curHP = 17;
        gPlaySt.chapterStateBits |= PLAY_FLAG_PREPSCREEN;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH06)->beginningSceneEvents, &tr);
        EXPECT(franz->curHP == 17);
        for (i = 0; i < 4; i++)
            EXPECT(CountBlueUnitsWithCharId(kCh06Join[i]) == 1);

        /* Negative control: dead Franz must not be resurrected by LOAD1(0x0) and must skip focus cleanly. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH06;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        EnsureBlueUnitAlive(GRADO_CHAR_FRANZ);
        franz = GetUnitFromCharId(GRADO_CHAR_FRANZ);
        franz->state |= US_DEAD;
        franz->curHP = 0;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH06)->beginningSceneEvents, &tr);
        EXPECT((franz->state & US_DEAD) != 0);
        EXPECT(!TraceHasFocusOnCharBeforePrep(&tr, GRADO_CHAR_FRANZ));
        sReturningJoinNegControlsPassed++;

        sReturningJoinChaptersVerified++;
        sReturningJoinAlliesVerified += 4;
    }

    /* 2. CH-08: Gerik, Marisa (Sword >= C), Tethys (3 returning allies) */
    {
        static const u8 kCh08Join[3] = {
            GRADO_CHAR_GERIK, GRADO_CHAR_MARISA, GRADO_CHAR_TETHYS,
        };
        struct Unit * marisa;

        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH08;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        for (i = 0; i < 3; i++)
            EXPECT(GetUnitFromCharId(kCh08Join[i]) == NULL);

        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH08)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(tr.load1BeforePrep == 1 && tr.load1SilentSkipCount == 0);
        EXPECT(tr.mussBeforePrep == 1 && tr.lastMussSong == SONG_COMRADES);
        EXPECT(tr.mureBeforePrep == 1);
        EXPECT(TraceHasFocusOnCharBeforePrep(&tr, GRADO_CHAR_GERIK));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH08_JOIN_MERCS));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS));
        for (i = 0; i < 3; i++)
        {
            struct Unit * u = GetUnitFromCharId(kCh08Join[i]);
            EXPECT(u != NULL && UNIT_FACTION(u) == FACTION_BLUE && (u->state & US_DEAD) == 0);
            EXPECT(CountBlueUnitsWithCharId(kCh08Join[i]) == 1);
        }
        marisa = GetUnitFromCharId(GRADO_CHAR_MARISA);
        EXPECT(marisa != NULL && marisa->ranks[ITYPE_SWORD] >= WPN_EXP_C);

        /* START-skip pass strictly before EventScr_CommonPrep (including Marisa Sword >= C). */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH08;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.simulateSkip = 1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH08)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1 && tr.load1BeforePrep == 1 && tr.load1SilentSkipCount == 1);
        EXPECT(tr.textCountBeforePrep == 0 && tr.mussBeforePrep == 0 && tr.focusCountBeforePrep == 0);
        for (i = 0; i < 3; i++)
        {
            struct Unit * u = GetUnitFromCharId(kCh08Join[i]);
            EXPECT(u != NULL && UNIT_FACTION(u) == FACTION_BLUE && (u->state & US_DEAD) == 0);
            EXPECT(CountBlueUnitsWithCharId(kCh08Join[i]) == 1);
        }
        marisa = GetUnitFromCharId(GRADO_CHAR_MARISA);
        EXPECT(marisa != NULL && marisa->ranks[ITYPE_SWORD] >= WPN_EXP_C);
        sReturningJoinSkipChaptersVerified++;

        /* Prep-reload idempotency. */
        marisa->ranks[ITYPE_SWORD] = WPN_EXP_A;
        gPlaySt.chapterStateBits |= PLAY_FLAG_PREPSCREEN;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH08)->beginningSceneEvents, &tr);
        EXPECT(marisa->ranks[ITYPE_SWORD] == WPN_EXP_A);
        for (i = 0; i < 3; i++)
            EXPECT(CountBlueUnitsWithCharId(kCh08Join[i]) == 1);

        sReturningJoinChaptersVerified++;
        sReturningJoinAlliesVerified += 3;
    }

    /* 3. CH-09: Artur (1 returning ally; pre-prep spotlight + preserved Green Talk recruitment & notice) */
    {
        struct Unit * artur;
        u16 flagVal = 0;

        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH09;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);

        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH09)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(TraceHasFocusOnCharBeforePrep(&tr, GRADO_CHAR_ARTUR));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH09_OPEN_ARTUR));
        artur = GetUnitFromCharId(GRADO_CHAR_ARTUR);
        EXPECT(artur != NULL && UNIT_FACTION(artur) == FACTION_GREEN);

        /* START-skip pass strictly before EventScr_CommonPrep preserves Green Artur without dialogue/focus. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH09;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.simulateSkip = 1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH09)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1 && tr.textCountBeforePrep == 0 && tr.focusCountBeforePrep == 0);
        artur = GetUnitFromCharId(GRADO_CHAR_ARTUR);
        EXPECT(artur != NULL && UNIT_FACTION(artur) == FACTION_GREEN);
        sReturningJoinSkipChaptersVerified++;

        /* Execute REAL EventScr_GradoCh09_TalkArtur from characterBasedEvents. */
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(FindChapterCharEventScr(GRADO_CHAPTER_CH09, GRADO_CHAR_ARTUR), &tr);
        EXPECT(tr.mussCount == 1 && tr.lastMussSong == SONG_COMRADES);
        EXPECT(tr.mureCount == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH09_TALK_ARTUR) == 1);
        EXPECT(CountTextShown(&tr, GRADO_MSG_UI_NOTICE_SCN_CH09_TALK_ARTUR) == 1);
        artur = GetUnitFromCharId(GRADO_CHAR_ARTUR);
        EXPECT(artur != NULL && UNIT_FACTION(artur) == FACTION_BLUE);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_ARTUR, GRADO_CHAPTER_CH09, &flagVal) == GRADO_STATE_VALUE_VALID
               && flagVal == 1);

        /* Negative control: dead Artur skips pre-prep focus cleanly without EVC_ERROR. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH09;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        GradoCh09_InitOpeningState();
        artur = GetUnitFromCharId(GRADO_CHAR_ARTUR);
        EXPECT(artur != NULL);
        artur->state |= US_DEAD;
        artur->curHP = 0;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH09)->beginningSceneEvents, &tr);
        EXPECT(!TraceHasFocusOnCharBeforePrep(&tr, GRADO_CHAR_ARTUR));
        sReturningJoinNegControlsPassed++;

        sReturningJoinChaptersVerified++;
        sReturningJoinAlliesVerified += 1;
    }

    /* 4. CH-12: Saleh, Ewan (2 returning allies; active-Knoll, START-skip & retired-Knoll controls) */
    {
        u16 ewanFlag = 0;

        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH12;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_SALEH) == NULL && GetUnitFromCharId(GRADO_CHAR_EWAN) == NULL);

        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH12)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1 && tr.load1BeforePrep == 1 && tr.load1SilentSkipCount == 0);
        EXPECT(tr.mussBeforePrep == 0 && tr.mureBeforePrep == 0 && tr.muscBeforePrep == 3);
        EXPECT(TraceHasFocusOnCharBeforePrep(&tr, GRADO_CHAR_SALEH));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH12_OPEN_01_TALK));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH12_JOIN_MAGES));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_UI_NOTICE_CH12_JOIN_MAGES));
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_SALEH) == 1);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_EWAN) == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_EWAN, GRADO_CHAPTER_CH12, &ewanFlag) == GRADO_STATE_VALUE_VALID
               && ewanFlag == 1);

        /* START-skip pass strictly before EventScr_CommonPrep (Saleh, Ewan & GRADO_FLAG_CH12_EWAN=1). */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH12;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        ewanFlag = 0;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.simulateSkip = 1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH12)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1 && tr.load1BeforePrep == 1 && tr.load1SilentSkipCount == 1);
        EXPECT(tr.textCountBeforePrep == 0 && tr.mussBeforePrep == 0 && tr.muscBeforePrep == 0 && tr.focusCountBeforePrep == 0);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_SALEH) == 1);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_EWAN) == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH12_EWAN, GRADO_CHAPTER_CH12, &ewanFlag) == GRADO_STATE_VALUE_VALID
               && ewanFlag == 1);
        sReturningJoinSkipChaptersVerified++;

        /* Retired Knoll omits Knoll's line while preserving Saleh & Ewan's join scene. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH12;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH12, 1);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH12)->beginningSceneEvents, &tr);
        EXPECT(!TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH12_OPEN_01_TALK));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH12_JOIN_MAGES));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_UI_NOTICE_CH12_JOIN_MAGES));
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_SALEH) == 1);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_EWAN) == 1);

        sReturningJoinChaptersVerified++;
        sReturningJoinAlliesVerified += 2;
    }

    /* 5. CH-13: Tana (1 returning ally; Lance >= A; active-Cormag, START-skip & retired-Cormag controls) */
    {
        struct Unit * tana;
        u16 tanaFlag = 0;

        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH13;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_TANA) == NULL);

        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH13)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1 && tr.load1BeforePrep == 1 && tr.load1SilentSkipCount == 0);
        EXPECT(tr.mussBeforePrep == 0 && tr.mureBeforePrep == 0 && tr.muscBeforePrep == 3);
        EXPECT(TraceHasFocusOnCharBeforePrep(&tr, GRADO_CHAR_TANA));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH13_TANA_JOIN));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH13_OPEN_01_TALK));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH13_JOIN_TANA));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_UI_NOTICE_CH13_JOIN_TANA));
        tana = GetUnitFromCharId(GRADO_CHAR_TANA);
        EXPECT(tana != NULL && UNIT_FACTION(tana) == FACTION_BLUE && tana->ranks[ITYPE_LANCE] >= WPN_EXP_A);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_TANA) == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH13_TANA_RETURN, GRADO_CHAPTER_CH13, &tanaFlag) == GRADO_STATE_VALUE_VALID
               && tanaFlag == 1);

        /* START-skip pass strictly before EventScr_CommonPrep (Tana, Lance >= A & GRADO_FLAG_CH13_TANA_RETURN=1). */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH13;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        tanaFlag = 0;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.simulateSkip = 1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH13)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1 && tr.load1BeforePrep == 1 && tr.load1SilentSkipCount == 1);
        EXPECT(tr.textCountBeforePrep == 0 && tr.mussBeforePrep == 0 && tr.muscBeforePrep == 0 && tr.focusCountBeforePrep == 0);
        tana = GetUnitFromCharId(GRADO_CHAR_TANA);
        EXPECT(tana != NULL && UNIT_FACTION(tana) == FACTION_BLUE && tana->ranks[ITYPE_LANCE] >= WPN_EXP_A);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_TANA) == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH13_TANA_RETURN, GRADO_CHAPTER_CH13, &tanaFlag) == GRADO_STATE_VALUE_VALID
               && tanaFlag == 1);
        sReturningJoinSkipChaptersVerified++;

        /* Retired Cormag omits Cormag's line while preserving Tana's join scene & Lance A floor. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH13;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH13, 1);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH13)->beginningSceneEvents, &tr);
        EXPECT(!TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH13_OPEN_01_TALK));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH13_JOIN_TANA));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_UI_NOTICE_CH13_JOIN_TANA));
        tana = GetUnitFromCharId(GRADO_CHAR_TANA);
        EXPECT(tana != NULL && tana->ranks[ITYPE_LANCE] >= WPN_EXP_A);

        sReturningJoinChaptersVerified++;
        sReturningJoinAlliesVerified += 1;
    }

    /* 6. CH-15: L'Arachel (Staff/Light >= C), Dozla (2 returning allies; normal, START-skip & reload) */
    {
        struct Unit * lar;
        struct Unit * doz;

        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH15;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_LARACHEL) == NULL && GetUnitFromCharId(GRADO_CHAR_DOZLA) == NULL);

        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH15)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1 && tr.load1BeforePrep == 1 && tr.load1SilentSkipCount == 0);
        EXPECT(tr.mussBeforePrep == 0 && tr.mureBeforePrep == 0 && tr.muscBeforePrep == 3);
        EXPECT(TraceHasFocusOnCharBeforePrep(&tr, GRADO_CHAR_LARACHEL));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH15_OPEN_01_TALK));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_SCN_CH15_JOIN_RAUSTEN));
        EXPECT(TraceHasMsgBeforePrep(&tr, GRADO_MSG_UI_NOTICE_CH15_JOIN_RAUSTEN));
        lar = GetUnitFromCharId(GRADO_CHAR_LARACHEL);
        doz = GetUnitFromCharId(GRADO_CHAR_DOZLA);
        EXPECT(lar != NULL && UNIT_FACTION(lar) == FACTION_BLUE
               && lar->ranks[ITYPE_STAFF] >= WPN_EXP_C && lar->ranks[ITYPE_LIGHT] >= WPN_EXP_C);
        EXPECT(doz != NULL && UNIT_FACTION(doz) == FACTION_BLUE);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_LARACHEL) == 1);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_DOZLA) == 1);

        /* START-skip pass strictly before EventScr_CommonPrep (L'Arachel Staff/Light >= C, Dozla). */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH15;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.simulateSkip = 1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH15)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1 && tr.load1BeforePrep == 1 && tr.load1SilentSkipCount == 1);
        EXPECT(tr.textCountBeforePrep == 0 && tr.mussBeforePrep == 0 && tr.muscBeforePrep == 0 && tr.focusCountBeforePrep == 0);
        lar = GetUnitFromCharId(GRADO_CHAR_LARACHEL);
        doz = GetUnitFromCharId(GRADO_CHAR_DOZLA);
        EXPECT(lar != NULL && UNIT_FACTION(lar) == FACTION_BLUE
               && lar->ranks[ITYPE_STAFF] >= WPN_EXP_C && lar->ranks[ITYPE_LIGHT] >= WPN_EXP_C);
        EXPECT(doz != NULL && UNIT_FACTION(doz) == FACTION_BLUE);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_LARACHEL) == 1);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_DOZLA) == 1);
        sReturningJoinSkipChaptersVerified++;

        /* Prep-reload idempotency. */
        gPlaySt.chapterStateBits |= PLAY_FLAG_PREPSCREEN;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH15)->beginningSceneEvents, &tr);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_LARACHEL) == 1);
        EXPECT(CountBlueUnitsWithCharId(GRADO_CHAR_DOZLA) == 1);

        sReturningJoinChaptersVerified++;
        sReturningJoinAlliesVerified += 2;
    }

    /* 7. Negative control: skip-disabled ASMC2 join loads normally but FAILS to load under START-skip. */
    {
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH06;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(EventScr_NegCtrl_SkipBrokenJoin, &tr);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_FRANZ) != NULL);

        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH06;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.simulateSkip = 1;
        tr.stopAtPrep = 1;
        RunEventScr(EventScr_NegCtrl_SkipBrokenJoin, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_FRANZ) == NULL);
        sReturningJoinNegControlsPassed++;
    }

    EXPECT(sReturningJoinChaptersVerified == 6);
    EXPECT(sReturningJoinSkipChaptersVerified == 6);
    EXPECT(sReturningJoinAlliesVerified == 13);
    EXPECT(sReturningJoinNegControlsPassed == 3);
}

/* =========================================================================
 * TC-GRADO-CURSOR-VISIBLE-001 (#697): Pre-Prep Map Sprite Refresh & Visible-Unit
 * Cursor Contract across ALL 22 Restoration of Grado Chapters & All 16 CUMO_CHAR Sites
 * ========================================================================= */
static int sOpeningMapSpritesChaptersVerified = 0;
static int sVisibleCursorSitesVerified = 0;
static int sVisibleCursorNegControlsVerified = 0;

static int CountCursorFocusOnChar(const struct ExecTrace * tr, u8 charId)
{
    int i, count = 0;

    for (i = 0; i + 3 < tr->focusStepCount; i++)
    {
        if (tr->focusSteps[i].kind == FOCUS_OP_CAMERA_CHAR && tr->focusSteps[i].arg == charId
            && tr->focusSteps[i + 1].kind == FOCUS_OP_CURSOR_CHAR && tr->focusSteps[i + 1].arg == charId
            && tr->focusSteps[i + 2].kind == FOCUS_OP_STALL
            && tr->focusSteps[i + 3].kind == FOCUS_OP_CURSOR_END)
            count++;
    }
    return count;
}

static CONST_DATA EventScr EventScr_NegCtrl_VisibleCursorGuardArtur[] = {
    SVAL(EVT_SLOT_2, GRADO_CHAR_ARTUR)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_ARTUR)
    CUMO_CHAR(GRADO_CHAR_ARTUR)
    STAL(45)
    CURE
LABEL(0x30)
    ENDA
};

static void RunCompiledAllChaptersVisibleCursorContract(void)
{
    static const u8 kAll22Chapters[22] = {
        CHAPTER_L_PROLOGUE, CHAPTER_L_1, CHAPTER_L_2, CHAPTER_L_3, CHAPTER_L_4,
        GRADO_CHAPTER_CH05, GRADO_CHAPTER_CH05X, GRADO_CHAPTER_CH06, GRADO_CHAPTER_CH07,
        GRADO_CHAPTER_CH08, GRADO_CHAPTER_CH09, GRADO_CHAPTER_CH10, GRADO_CHAPTER_CH11,
        GRADO_CHAPTER_CH12, GRADO_CHAPTER_CH13, GRADO_CHAPTER_CH14, GRADO_CHAPTER_CH15,
        GRADO_CHAPTER_CH16, GRADO_CHAPTER_CH17, GRADO_CHAPTER_CH18, GRADO_CHAPTER_CH18X,
        GRADO_CHAPTER_CHFINAL,
    };
    struct ExecTrace tr;
    int idx;

    sOpeningMapSpritesChaptersVerified = 0;
    sVisibleCursorSitesVerified = 0;
    sVisibleCursorNegControlsVerified = 0;

    /* 1. ALL 22 chapters' pre-prep opening scenes: starting from realistic post-ChapterChangeUnitCleanup
     *    state (empty gBmMapUnit, empty gSMSHandleArray, carried-over Amelia US_HIDDEN | US_NOT_DEPLOYED
     *    for CH-01..CH-FINAL), EVERY chapter MUST populate real src/bmudisp.c::gSMSHandleArray BEFORE
     *    the first FADU(16) and before any pre-prep CUMO_CHAR executes! */
    for (idx = 0; idx < 22; idx++)
    {
        u8 ch = kAll22Chapters[idx];
        const struct ChapterEventGroup * grp = GetChapterEventDataPointer(ch);
        int i, visibleCount = 0;

        EXPECT(grp != NULL && grp->beginningSceneEvents != NULL);
        ResetCampaignStart();
        gPlaySt.chapterIndex = ch;
        if (ch != CHAPTER_L_PROLOGUE)
        {
            struct Unit * amelia;
            EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
            amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            EXPECT(amelia != NULL);
            /* Mirror ChapterChangeUnitCleanup(): carried-over blue units start US_HIDDEN before Prep. */
            amelia->state |= (US_HIDDEN | US_NOT_DEPLOYED);
            amelia->pMapSpriteHandle = NULL;
        }
        EXPECT(gSMSHandleArray[0].pNext == NULL);

        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(grp->beginningSceneEvents, &tr);
        EXPECT(tr.firstFaduSeen == 1);
        EXPECT(tr.hasSpritesAtFirstFadu == 1);
        EXPECT(gSMSHandleArray[0].pNext != NULL);
        if (ch != CHAPTER_L_PROLOGUE)
            EXPECT(tr.prepHit == 1);

        for (i = 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * u = GetUnit(i);
            if (!UNIT_IS_VALID(u) || (u->state & (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED | US_RESCUED | US_BIT9)) != 0)
                continue;
            EXPECT(u->xPos >= 0 && u->xPos < gBmMapSize.x && u->yPos >= 0 && u->yPos < gBmMapSize.y);
            EXPECT(gBmMapUnit[u->yPos][u->xPos] == (u8)u->index);
            EXPECT(u->pMapSpriteHandle != NULL && (u->pMapSpriteHandle->config & 0x80) == 0);
            EXPECT(u->pMapSpriteHandle->xDisplay == u->xPos * 16 && u->pMapSpriteHandle->yDisplay == u->yPos * 16);
            visibleCount++;
        }
        EXPECT(visibleCount > 0);

        /* Verify the 6 pre-prep CUMO_CHAR opening sites explicitly! */
        if (ch == GRADO_CHAPTER_CH06)
        {
            EXPECT(Grado_IsUnitVisibleOnMap(GRADO_CHAR_FRANZ));
            EXPECT(CountCursorFocusOnChar(&tr, GRADO_CHAR_FRANZ) == 1);
            sVisibleCursorSitesVerified++;
        }
        else if (ch == GRADO_CHAPTER_CH08)
        {
            EXPECT(Grado_IsUnitVisibleOnMap(GRADO_CHAR_GERIK));
            EXPECT(CountCursorFocusOnChar(&tr, GRADO_CHAR_GERIK) == 1);
            sVisibleCursorSitesVerified++;
        }
        else if (ch == GRADO_CHAPTER_CH09)
        {
            struct Unit * artur = GetUnitFromCharId(GRADO_CHAR_ARTUR);
            EXPECT(artur != NULL && UNIT_FACTION(artur) == FACTION_GREEN);
            EXPECT(artur->xPos == 13 && artur->yPos == 12);
            EXPECT(gBmMapUnit[12][13] == (u8)artur->index);
            EXPECT(artur->pMapSpriteHandle != NULL
                   && artur->pMapSpriteHandle->xDisplay == 13 * 16
                   && artur->pMapSpriteHandle->yDisplay == 12 * 16);
            EXPECT(Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
            EXPECT(CountCursorFocusOnChar(&tr, GRADO_CHAR_ARTUR) == 1);
            sVisibleCursorSitesVerified++;
        }
        else if (ch == GRADO_CHAPTER_CH12)
        {
            EXPECT(Grado_IsUnitVisibleOnMap(GRADO_CHAR_SALEH));
            EXPECT(CountCursorFocusOnChar(&tr, GRADO_CHAR_SALEH) == 1);
            sVisibleCursorSitesVerified++;
        }
        else if (ch == GRADO_CHAPTER_CH13)
        {
            EXPECT(Grado_IsUnitVisibleOnMap(GRADO_CHAR_TANA));
            EXPECT(CountCursorFocusOnChar(&tr, GRADO_CHAR_TANA) == 1);
            sVisibleCursorSitesVerified++;
        }
        else if (ch == GRADO_CHAPTER_CH15)
        {
            EXPECT(Grado_IsUnitVisibleOnMap(GRADO_CHAR_LARACHEL));
            EXPECT(CountCursorFocusOnChar(&tr, GRADO_CHAR_LARACHEL) == 1);
            sVisibleCursorSitesVerified++;
        }

        sOpeningMapSpritesChaptersVerified++;
    }
    EXPECT(sOpeningMapSpritesChaptersVerified == 22);

    /* 2. Verify the remaining 10 mid-chapter CUMO_CHAR sites (6 already checked via RunCompiledMidMapEnemyFocusContract
     *    + CH-02 Turn 2 Roderich x2 + CH-03 PostAction Baldric + CH-18 LundTurnEscape Lund = all 16/16 sites!). */
    sVisibleCursorSitesVerified += sMidMapEnemyFocusEventsVerified; /* +6 (CH-00 x2, CH-01 x2, CH-03 T2, CH-04 T3) */

    /* CH-02 Turn 2 Roderich x2 (challenge + withdraw) */
    {
        static const int kCh02Menus[2] = { 0, 0 }; /* CENTRAL, Yes */
        SetupIsolatedChapterForGoldAudit(CHAPTER_L_2);
        GradoCh02_InitOpeningState();
        EXPECT(Grado_IsUnitVisibleOnMap(GRADO_CHAR_RODERICH));
        QueueMenus(kCh02Menus, 2);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(FindChapterTurnEventScr(CHAPTER_L_2, 2, FACTION_BLUE), &tr);
        QueueMenus(NULL, 0);
        EXPECT(CountCursorFocusOnChar(&tr, GRADO_CHAR_RODERICH) == 2);
        sVisibleCursorSitesVerified += 2;
    }

    /* CH-03 PostAction Baldric withdrawal focus */
    {
        struct Unit * baldric;
        SetupIsolatedChapterForGoldAudit(CHAPTER_L_3);
        GradoCh03_InitOpeningState();
        baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        EXPECT(baldric != NULL && Grado_IsUnitVisibleOnMap(GRADO_CHAR_BALDRIC));
        baldric->curHP = 5;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(FindChapterMiscAfevScr(CHAPTER_L_3, 0), &tr);
        EXPECT(CountCursorFocusOnChar(&tr, GRADO_CHAR_BALDRIC) == 1);
        sVisibleCursorSitesVerified++;
    }

    /* CH-18 LundTurnEscape focus */
    {
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH18);
        GradoState_WriteSymbol(GRADO_FLAG_CH14_ELWIN_SAVED, GRADO_CHAPTER_CH18, 1);
        GradoState_WriteSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, 1);
        GradoCh18_InitOpeningState();
        EXPECT(Grado_IsUnitVisibleOnMap(GRADO_CHAR_LUND));
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_GradoCh18_LundTurnEscape, &tr);
        EXPECT(CountCursorFocusOnChar(&tr, GRADO_CHAR_LUND) == 1);
        sVisibleCursorSitesVerified++;
    }
    EXPECT(sVisibleCursorSitesVerified == 16);

    /* 3. Eight adversarial negative controls proving Grado_IsUnitVisibleOnMap / Grado_SlotCIsUnitVisibleOnMap
     *    rejects every non-visible unit state and skips CAMERA_CAHR / CUMO_CHAR cleanly without EVC_ERROR! */
    {
        static const struct UnitDefinition kRawArtur[] = {
            { .charIndex = GRADO_CHAR_ARTUR, .classIndex = CLASS_MONK, .allegiance = FACTION_ID_GREEN, .level = 9, .xPosition = 10, .yPosition = 8 },
            { 0 },
        };
        struct Unit * u;

        /* Neg 1: Exact pre-fix CH-09 defect — raw LoadUnits() WITHOUT RefreshEntityBmMaps/RefreshUnitSprites! */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH09;
        LoadUnits(kRawArtur);
        u = GetUnitFromCharId(GRADO_CHAR_ARTUR);
        EXPECT(u != NULL && (u->state & US_DEAD) == 0 && u->xPos == 10 && u->yPos == 8);
        EXPECT(gBmMapUnit[8][10] == 0 && u->pMapSpriteHandle == NULL);
        EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_VisibleCursorGuardArtur, &tr);
        EXPECT(tr.focusStepCount == 0);
        sVisibleCursorNegControlsVerified++;

        /* Positive flip check: calling Grado_RefreshMapUnits() immediately makes the exact same Artur visible! */
        Grado_RefreshMapUnits();
        EXPECT(Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_VisibleCursorGuardArtur, &tr);
        EXPECT(CountCursorFocusOnChar(&tr, GRADO_CHAR_ARTUR) == 1);

        /* Neg 2: US_HIDDEN unit skips cursor even with prior sprite handle */
        u->state |= US_HIDDEN;
        EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_VisibleCursorGuardArtur, &tr);
        EXPECT(tr.focusStepCount == 0);
        u->state &= ~US_HIDDEN;
        sVisibleCursorNegControlsVerified++;

        /* Neg 3: US_DEAD unit (including CH-18 Lund which previously used weak CHECK_EXISTS!) */
        {
            struct Unit * lund;
            SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH18);
            GradoState_WriteSymbol(GRADO_FLAG_CH14_ELWIN_SAVED, GRADO_CHAPTER_CH18, 1);
            GradoState_WriteSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, 1);
            GradoCh18_InitOpeningState();
            lund = GetUnitFromCharId(GRADO_CHAR_LUND);
            EXPECT(lund != NULL);
            lund->state |= US_DEAD;
            lund->curHP = 0;
            EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_LUND));
            memset(&tr, 0, sizeof(tr));
            tr.mnc2Target = -1;
            RunEventScr(EventScr_GradoCh18_LundTurnEscape, &tr);
            EXPECT(tr.focusStepCount == 0);
            sVisibleCursorNegControlsVerified++;
        }

        /* Neg 4: US_NOT_DEPLOYED */
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH09;
        GradoCh09_InitOpeningState();
        u = GetUnitFromCharId(GRADO_CHAR_ARTUR);
        EXPECT(u != NULL && Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        u->state |= US_NOT_DEPLOYED;
        EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_VisibleCursorGuardArtur, &tr);
        EXPECT(tr.focusStepCount == 0);
        u->state &= ~US_NOT_DEPLOYED;
        sVisibleCursorNegControlsVerified++;

        /* Neg 5: US_RESCUED */
        u->state |= US_RESCUED;
        EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_VisibleCursorGuardArtur, &tr);
        EXPECT(tr.focusStepCount == 0);
        u->state &= ~US_RESCUED;
        sVisibleCursorNegControlsVerified++;

        /* Neg 6: US_BIT9 (fog-hidden) */
        u->state |= US_BIT9;
        EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_VisibleCursorGuardArtur, &tr);
        EXPECT(tr.focusStepCount == 0);
        u->state &= ~US_BIT9;
        sVisibleCursorNegControlsVerified++;

        /* Neg 7: HideUnitSprite() (real src/bmudisp.c sets config |= 0x80) */
        HideUnitSprite(u);
        EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_VisibleCursorGuardArtur, &tr);
        EXPECT(tr.focusStepCount == 0);
        ShowUnitSprite(u);
        EXPECT(Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        sVisibleCursorNegControlsVerified++;

        /* Neg 8: Stale sprite display position / overwritten gBmMapUnit tile */
        u->pMapSpriteHandle->xDisplay = (s16)((u->xPos + 1) * 16);
        EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        u->pMapSpriteHandle->xDisplay = (s16)(u->xPos * 16);
        gBmMapUnit[u->yPos][u->xPos] = 0;
        EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_ARTUR));
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_VisibleCursorGuardArtur, &tr);
        EXPECT(tr.focusStepCount == 0);
        sVisibleCursorNegControlsVerified++;

        /* Verify event-side ClearUnit paths immediately vacate gBmMapUnit & sprite handles
         * (e.g., CH-18 non-lethal Roderich capture & CH-03 Kahn faction switch). */
        {
            struct Unit * rod;
            int rx, ry;
            SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH18);
            GradoCh18_InitOpeningState();
            rod = GetUnitFromCharId(GRADO_CHAR_RODERICH);
            EXPECT(rod != NULL && Grado_IsUnitVisibleOnMap(GRADO_CHAR_RODERICH));
            rx = rod->xPos;
            ry = rod->yPos;
            EXPECT(GradoCh18_CaptureRoderich() == 1);
            EXPECT(gBmMapUnit[ry][rx] == 0);
            EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_RODERICH));
        }
        {
            struct Unit * baldric;
            int bx, by;
            SetupIsolatedChapterForGoldAudit(CHAPTER_L_3);
            GradoCh03_InitOpeningState();
            baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
            EXPECT(baldric != NULL && Grado_IsUnitVisibleOnMap(GRADO_CHAR_BALDRIC));
            bx = baldric->xPos;
            by = baldric->yPos;
            EXPECT(GradoCh03_ApplyFactionSwitch() > 0);
            EXPECT(gBmMapUnit[by][bx] == 0);
            EXPECT(!Grado_IsUnitVisibleOnMap(GRADO_CHAR_BALDRIC));
        }
    }
    EXPECT(sVisibleCursorNegControlsVerified == 8);
}

/* =========================================================================
 * TC-GRADO-RECRUIT-BGM-001 (#699): Recruitment & Join Event BGM Contract
 * Exercises ALL 18 compiled character join/recruitment event scripts across
 * all 12 chapters where the 23 post-prologue playable characters join,
 * enforcing FE8's m4a BGM1 (ms=0) vs BGM2 (ms=1) hardware contract:
 *   - OverrideBgm/MUSS and _RestoreBgm/MURE pause and resume gMPlayInfo_BGM2
 *     (ms=1) while playing the override on gMPlayInfo_BGM1 (ms=0). Therefore
 *     MUSS/MURE is ONLY valid when interrupting an ms=1 (BGM2) track!
 *   - All 12 BGM2-backed join scripts (11 mid-map MAP_BGM_BLUE scripts +
 *     CH-08 Opening's SONG_TENSION [ms=1]) emit balanced
 *     MUSS(SONG_COMRADES) -> STAL(33) -> join TEXTSHOW -> MURE(0x2) with
 *     interrupted BGM verified ms=1 (BGM2).
 *   - All 6 BGM1-backed / cutscene join scripts (CH-02 Ending Knoll,
 *     CH-03 Opening Cormag [both default & LOCAL branches], CH-06 Opening,
 *     CH-12 Opening, CH-13 Opening, CH-15 Opening) transition via
 *     MUSC(SONG_COMRADES) -> join TEXTSHOW -> MUSC(<restored/epilogue song>)
 *     with zero MUSS/MURE (avoiding dead silence on BGM1 after MURE).
 *   - 10 negative controls reject non-recruiting branches, non-recruit talks,
 *     missing BGM, unbalanced MUSS, missing STAL(33), and MUSS interrupting
 *     an ms=0 (BGM1) track.
 * ========================================================================= */
static int sRecruitJoinBgmScriptsVerified = 0;
static int sRecruitJoinBgmAlliesVerified = 0;
static int sRecruitJoinBgmNegControlsVerified = 0;

/* Mirrors sound/song_table.s player slot (ms == 1 -> gMPlayInfo_BGM2; ms == 0 -> gMPlayInfo_BGM1). */
static int Grado_SongUsesBgm2(u16 songId)
{
    switch (songId)
    {
        case SONG_RISE_ABOVE:
        case SONG_FOLLOW_ME:
        case SONG_DETERMINATION:
        case SONG_TRUTH_DESPAIR_AND_HOPE:
        case SONG_LAND_OF_PROMISE:
        case SONG_SHADOWS_APPROACH:
        case SONG_CONFRONT_THE_PAST:
        case SONG_THE_FINAL_BATTLE:
        case SONG_TENSION:
        case SONG_RAID:
        case SONG_GRIM_JOURNEY:
        case SONG_VICTORY:
        case SONG_INTO_THE_SHADOW_OF_VICTORY:
            return 1;
        default:
            return 0;
    }
}

static const EventScr * FindChapterCharEventScrByPair(u8 chapterIndex, u8 speakerPid, u8 targetPid)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(chapterIndex);
    const EventListScr * p;
    int guard = 0;

    EXPECT(grp != NULL && grp->characterBasedEvents != NULL);
    p = grp->characterBasedEvents;
    while (guard++ < 128)
    {
        u16 cmdId = (u16)(p[0] & 0xFFFFu);
        int wlen = EventListCmdWordLen(cmdId);
        if (cmdId == EVT_LIST_CMD_END)
            break;
        if (cmdId == EVT_LIST_CMD_CHAR)
        {
            u32 arg = (u32)p[2];
            u8 pidA = (u8)(arg & 0xFFu);
            u8 pidB = (u8)((arg >> 8) & 0xFFu);
            if (pidA == speakerPid && pidB == targetPid)
            {
                EXPECT(p[1] != 0 && (intptr_t)p[1] != EVENT_NOSCRIPT);
                return (const EventScr *)(uintptr_t)p[1];
            }
        }
        p += wlen;
    }
    FailTest("FindChapterCharEventScrByPair: pair not found in characterBasedEvents", __LINE__);
    return NULL;
}

static int IsMusicChangeOp(u8 kind)
{
    return (kind == BGM_OP_MUSC || kind == BGM_OP_BGM13
            || kind == BGM_OP_MUSS || kind == BGM_OP_MURE) ? 1 : 0;
}

static int EvalRecruitOverrideBgmSequence(
    const struct ExecTrace * tr,
    u16 expectedJoinMsg,
    u16 expectedNoticeAfterRestore)
{
    int i;
    int iMuss = -1, iText = -1, iMure = -1, iNotice = -1;
    int mcIdx[8];
    int mcCount = 0;

    if (tr == NULL || tr->mussCount != 1 || tr->mureCount != 1)
        return 0;
    if (!Grado_SongUsesBgm2(tr->mussInterruptedSong))
        return 0;

    for (i = 0; i < tr->bgmStepCount; i++)
    {
        u8 kind = tr->bgmSteps[i].kind;
        u16 arg = tr->bgmSteps[i].arg;

        if (IsMusicChangeOp(kind))
        {
            if (mcCount >= 8)
                return 0;
            mcIdx[mcCount++] = i;
        }
        if (kind == BGM_OP_TEXT && arg == expectedJoinMsg && iText < 0)
            iText = i;
        else if (expectedNoticeAfterRestore != 0 && kind == BGM_OP_TEXT
                 && arg == expectedNoticeAfterRestore && iNotice < 0)
            iNotice = i;
    }

    if (mcCount == 2)
    {
        if (!(tr->bgmSteps[mcIdx[0]].kind == BGM_OP_MUSS && tr->bgmSteps[mcIdx[0]].arg == SONG_COMRADES
              && tr->bgmSteps[mcIdx[1]].kind == BGM_OP_MURE && tr->bgmSteps[mcIdx[1]].arg == 0x2))
            return 0;
        iMuss = mcIdx[0];
        iMure = mcIdx[1];
    }
    else if (mcCount == 3)
    {
        if (!(mcIdx[0] == 0
              && tr->bgmSteps[mcIdx[0]].kind == BGM_OP_MUSC
              && Grado_SongUsesBgm2(tr->bgmSteps[mcIdx[0]].arg)
              && tr->bgmSteps[mcIdx[1]].kind == BGM_OP_MUSS && tr->bgmSteps[mcIdx[1]].arg == SONG_COMRADES
              && tr->bgmSteps[mcIdx[2]].kind == BGM_OP_MURE && tr->bgmSteps[mcIdx[2]].arg == 0x2))
            return 0;
        iMuss = mcIdx[1];
        iMure = mcIdx[2];
    }
    else
    {
        return 0;
    }

    if (iText < 0)
        return 0;
    if (iMuss + 1 >= tr->bgmStepCount
        || tr->bgmSteps[iMuss + 1].kind != BGM_OP_STAL
        || tr->bgmSteps[iMuss + 1].arg != 33u)
        return 0;
    if (!(iMuss + 1 < iText && iText < iMure))
        return 0;
    if (expectedNoticeAfterRestore != 0 && !(iMure < iNotice))
        return 0;
    return 1;
}

static int EvalOpeningMuscJoinBgmSequence(
    const struct ExecTrace * tr,
    u16 expectedOpenSong,
    u16 expectedJoinMsg,
    u16 expectedAfterRestoreMsg)
{
    int i;
    int iOpen1 = -1, iComrades = -1, iText = -1, iOpen2 = -1, iAfter = -1;
    int mcIdx[8];
    int mcCount = 0;

    if (tr == NULL || tr->mussCount != 0 || tr->mureCount != 0)
        return 0;
    if (Grado_SongUsesBgm2(expectedOpenSong))
        return 0;

    for (i = 0; i < tr->bgmStepCount; i++)
    {
        u8 kind = tr->bgmSteps[i].kind;
        u16 arg = tr->bgmSteps[i].arg;

        if (IsMusicChangeOp(kind))
        {
            if (mcCount >= 8)
                return 0;
            mcIdx[mcCount++] = i;
        }
        else if (kind == BGM_OP_TEXT && arg == expectedJoinMsg && iText < 0)
            iText = i;
        else if (expectedAfterRestoreMsg != 0 && kind == BGM_OP_TEXT
                 && arg == expectedAfterRestoreMsg && iAfter < 0)
            iAfter = i;
    }

    if (mcCount != 3)
        return 0;
    iOpen1 = mcIdx[0];
    iComrades = mcIdx[1];
    iOpen2 = mcIdx[2];
    if (!(tr->bgmSteps[iOpen1].kind == BGM_OP_MUSC && tr->bgmSteps[iOpen1].arg == expectedOpenSong
          && tr->bgmSteps[iComrades].kind == BGM_OP_MUSC && tr->bgmSteps[iComrades].arg == SONG_COMRADES
          && tr->bgmSteps[iOpen2].kind == BGM_OP_MUSC && tr->bgmSteps[iOpen2].arg == expectedOpenSong))
        return 0;
    if (!(iOpen1 == 0 && iOpen1 < iComrades && iComrades < iText && iText < iOpen2))
        return 0;
    if (expectedAfterRestoreMsg != 0 && !(iOpen2 < iAfter))
        return 0;
    return 1;
}

static int EvalCh02EndingKnollBgmSequence(const struct ExecTrace * tr, u16 expectedLeadMsg)
{
    int i;
    int iComrades = -1, iLead = -1, iPart3 = -1, iVictory = -1, iNotice = -1, iEndPart1 = -1;
    int mcIdx[8];
    int mcCount = 0;

    if (tr == NULL || tr->mussCount != 0 || tr->mureCount != 0)
        return 0;

    for (i = 0; i < tr->bgmStepCount; i++)
    {
        u8 kind = tr->bgmSteps[i].kind;
        u16 arg = tr->bgmSteps[i].arg;

        if (IsMusicChangeOp(kind))
        {
            if (mcCount >= 8)
                return 0;
            mcIdx[mcCount++] = i;
        }
        else if (kind == BGM_OP_TEXT && arg == expectedLeadMsg && iLead < 0)
            iLead = i;
        else if (kind == BGM_OP_TEXT && arg == GRADO_MSG_SCN_CH02_END_KNOLL_PART3 && iPart3 < 0)
            iPart3 = i;
        else if (kind == BGM_OP_TEXT && arg == GRADO_MSG_SCN_CH02_END_KNOLL_RECRUIT_NOTICE && iNotice < 0)
            iNotice = i;
        else if (kind == BGM_OP_TEXT && arg == GRADO_MSG_SCN_CH02_END_01_PART1 && iEndPart1 < 0)
            iEndPart1 = i;
    }

    if (mcCount != 2)
        return 0;
    iComrades = mcIdx[0];
    iVictory = mcIdx[1];
    if (!(tr->bgmSteps[iComrades].kind == BGM_OP_MUSC && tr->bgmSteps[iComrades].arg == SONG_COMRADES
          && tr->bgmSteps[iVictory].kind == BGM_OP_MUSC && tr->bgmSteps[iVictory].arg == SONG_INTO_THE_SHADOW_OF_VICTORY))
        return 0;

    return (iComrades == 0
            && iComrades < iLead && iLead < iPart3 && iPart3 < iVictory
            && iVictory < iNotice && iNotice < iEndPart1) ? 1 : 0;
}

static CONST_DATA EventScr EventScr_NegCtrl_RecruitMissingBgm[] = {
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA
    ASMC(GradoCh09_RecruitElna)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_NegCtrl_RecruitUnbalancedMuss[] = {
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA
    ASMC(GradoCh09_RecruitElna)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_NegCtrl_RecruitMissingStall[] = {
    MUSS(SONG_COMRADES)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA
    ASMC(GradoCh09_RecruitElna)
    MURE(0x2)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_NegCtrl_MussInterruptsBgm1[] = {
    MUSC(SONG_INDIGNATION)
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH03_OPEN_01_TALK) TEXTEND REMA
    MURE(0x2)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_NegCtrl_MuscfastBgm1BeforeMuss[] = {
    MUSCFAST(SONG_INDIGNATION)
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA
    ASMC(GradoCh09_RecruitElna)
    MURE(0x2)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_NegCtrl_Bgm13FadeOutBeforeMuss[] = {
    MUSCFAST(SONG_SILENT)
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA
    ASMC(GradoCh09_RecruitElna)
    MURE(0x2)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_NegCtrl_Bgm13FadeOutInOpening[] = {
    MUSC(SONG_INDIGNATION)
    MUSC(SONG_COMRADES)
    MUSCFAST(SONG_SILENT)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH03_OPEN_01_TALK) TEXTEND REMA
    MUSC(SONG_INDIGNATION)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_NegCtrl_Bgm13FadeOutInKnollEnding[] = {
    MUSC(SONG_COMRADES)
    MUSCFAST(SONG_SILENT)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_ACTIVE) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_PART3) TEXTEND REMA
    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_RECRUIT_NOTICE) TEXTEND REMA
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_PART1) TEXTEND REMA
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_NegCtrl_Bgm13InsideMussWindow[] = {
    MUSS(SONG_COMRADES)
    STAL(33)
    MUSCFAST(SONG_SILENT)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA
    ASMC(GradoCh09_RecruitElna)
    MURE(0x2)
    EVBIT_T(7) ENDA
};

static void InitMapBgmTrace(struct ExecTrace * tr, u8 chapterIndex)
{
    memset(tr, 0, sizeof(*tr));
    tr->mnc2Target = -1;
    tr->activeBgm = GetROMChapterStruct(chapterIndex)->mapBgmIds[MAP_BGM_BLUE];
}

static void RunCompiledAllRecruitJoinBgmContract(void)
{
    struct ExecTrace tr;

    sRecruitJoinBgmScriptsVerified = 0;
    sRecruitJoinBgmAlliesVerified = 0;
    sRecruitJoinBgmNegControlsVerified = 0;

    /* 1. CH-01 Village 2: Amelia recruits Reva (+1 ally, BGM2); non-Amelia negative control. */
    {
        const EventScr * scr = FindChapterLocEventScr(CHAPTER_L_1, 11, 7);

        SetupIsolatedChapterForGoldAudit(CHAPTER_L_1);
        GradoCh01_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(gActiveUnit != NULL);
        InitMapBgmTrace(&tr, CHAPTER_L_1);
        RunEventScr(scr, &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH01_TALK_REVA, GRADO_MSG_UI_NOTICE_SCN_CH01_TALK_REVA) == 1);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_REVA)) == FACTION_BLUE);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 1;

        /* Negative control 1: non-Amelia visitor gets VISIT_V2_OTHER with zero MUSS/MURE. */
        SetupIsolatedChapterForGoldAudit(CHAPTER_L_1);
        EnsureBlueUnitAlive(GRADO_CHAR_DUESSEL);
        GradoCh01_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        EXPECT(gActiveUnit != NULL);
        InitMapBgmTrace(&tr, CHAPTER_L_1);
        RunEventScr(scr, &tr);
        EXPECT(tr.mussCount == 0 && tr.mureCount == 0);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH01_VISIT_V2_OTHER) == 1);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) == NULL);
        sRecruitJoinBgmNegControlsVerified++;
    }

    /* 2-3. CH-02 Odo: TalkOdoByDuessel & TalkOdoByAmelia (+1 ally, BGM2). */
    {
        static const struct { u8 spk; u16 msg; } kOdo[2] = {
            { GRADO_CHAR_DUESSEL, GRADO_MSG_SCN_CH02_TALK_ODO_DUESSEL },
            { GRADO_CHAR_AMELIA,  GRADO_MSG_SCN_CH02_TALK_ODO_AMELIA },
        };
        int k;

        for (k = 0; k < 2; k++)
        {
            SetupIsolatedChapterForGoldAudit(CHAPTER_L_2);
            EnsureBlueUnitAlive(GRADO_CHAR_DUESSEL);
            GradoCh02_InitOpeningState();
            gActiveUnit = GetUnitFromCharId(kOdo[k].spk);
            EXPECT(gActiveUnit != NULL);
            InitMapBgmTrace(&tr, CHAPTER_L_2);
            RunEventScr(FindChapterCharEventScrByPair(CHAPTER_L_2, kOdo[k].spk, GRADO_CHAR_ODO), &tr);
            EXPECT(EvalRecruitOverrideBgmSequence(&tr, kOdo[k].msg, GRADO_MSG_SCN_CH02_TALK_ODO_PART3) == 1);
            EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_ODO)) == FACTION_BLUE);
            sRecruitJoinBgmScriptsVerified++;
        }
        sRecruitJoinBgmAlliesVerified += 1;
    }

    /* 4-5. CH-02 Perrin: TalkPerrinByAmelia & TalkPerrinByDuessel (+1 ally, BGM2). */
    {
        static const struct { u8 spk; u16 msg; } kPerrin[2] = {
            { GRADO_CHAR_AMELIA,  GRADO_MSG_SCN_CH02_TALK_PERRIN_AMELIA },
            { GRADO_CHAR_DUESSEL, GRADO_MSG_SCN_CH02_TALK_PERRIN_DUESSEL },
        };
        int k;

        for (k = 0; k < 2; k++)
        {
            SetupIsolatedChapterForGoldAudit(CHAPTER_L_2);
            EnsureBlueUnitAlive(GRADO_CHAR_DUESSEL);
            GradoCh02_InitOpeningState();
            gActiveUnit = GetUnitFromCharId(kPerrin[k].spk);
            EXPECT(gActiveUnit != NULL);
            InitMapBgmTrace(&tr, CHAPTER_L_2);
            RunEventScr(FindChapterCharEventScrByPair(CHAPTER_L_2, kPerrin[k].spk, GRADO_CHAR_PERRIN), &tr);
            EXPECT(EvalRecruitOverrideBgmSequence(&tr, kPerrin[k].msg, GRADO_MSG_SCN_CH02_TALK_PERRIN_PART3) == 1);
            EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_PERRIN)) == FACTION_BLUE);
            sRecruitJoinBgmScriptsVerified++;
        }
        sRecruitJoinBgmAlliesVerified += 1;
    }

    /* 6. CH-02 Ending: Knoll joins (+1 ally; MUSC transition on both Duessel-active and Duessel-retired). */
    {
        SetupIsolatedChapterForGoldAudit(CHAPTER_L_2);
        EnsureBlueUnitAlive(GRADO_CHAR_DUESSEL);
        GradoCh02_InitOpeningState();
        InitMapBgmTrace(&tr, CHAPTER_L_2);
        RunEventScr(GetChapterEventDataPointer(CHAPTER_L_2)->endingSceneEvents, &tr);
        EXPECT(EvalCh02EndingKnollBgmSequence(&tr, GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_ACTIVE) == 1);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_KNOLL) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_KNOLL)) == FACTION_BLUE);

        SetupIsolatedChapterForGoldAudit(CHAPTER_L_2);
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_2, 1);
        GradoCh02_InitOpeningState();
        InitMapBgmTrace(&tr, CHAPTER_L_2);
        RunEventScr(GetChapterEventDataPointer(CHAPTER_L_2)->endingSceneEvents, &tr);
        EXPECT(EvalCh02EndingKnollBgmSequence(&tr, GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_RETIRED) == 1);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_KNOLL) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_KNOLL)) == FACTION_BLUE);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 1;
    }

    /* 7. CH-03 Opening: Cormag joins pre-prep (+1 ally; BGM1 MUSC transition on both default & LOCAL). */
    {
        ResetCampaignStart();
        gPlaySt.chapterIndex = CHAPTER_L_3;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(CHAPTER_L_3)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(EvalOpeningMuscJoinBgmSequence(&tr, SONG_INDIGNATION, GRADO_MSG_SCN_CH03_OPEN_01_TALK, 0) == 1);
        EXPECT(GetUnitFromCharId(GRADO_CHAR_CORMAG) != NULL && UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_CORMAG)) == FACTION_BLUE);

        /* LOCAL legitimacy branch: post-restore GRADO_MSG_SCN_CH03_OPEN_01_LOCAL plays under restored SONG_INDIGNATION! */
        ResetCampaignStart();
        gPlaySt.chapterIndex = CHAPTER_L_3;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_3, GRADO_LEGITIMACY_LOCAL);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(CHAPTER_L_3)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(EvalOpeningMuscJoinBgmSequence(
            &tr, SONG_INDIGNATION, GRADO_MSG_SCN_CH03_OPEN_01_TALK, GRADO_MSG_SCN_CH03_OPEN_01_LOCAL) == 1);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 1;
    }

    /* 8. CH-04 TalkRein: any Blue recruits Rein (+1 ally, BGM2). */
    {
        SetupIsolatedChapterForGoldAudit(CHAPTER_L_4);
        GradoCh04_InitOpeningState();
        InitMapBgmTrace(&tr, CHAPTER_L_4);
        RunEventScr(FindChapterCharEventScrByPair(CHAPTER_L_4, 0, GRADO_CHAR_REIN), &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH04_TALK_REIN, GRADO_MSG_UI_NOTICE_SCN_CH04_TALK_REIN) == 1);
        EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_REIN)) == FACTION_BLUE);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 1;
    }

    /* 9. CH-05 TalkVera: any Blue recruits Vera (+1 ally, BGM2). */
    {
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH05);
        GradoCh05_InitOpeningState();
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH05);
        RunEventScr(FindChapterCharEventScrByPair(GRADO_CHAPTER_CH05, 0, GRADO_CHAR_VERA), &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH05_TALK_VERA, 0) == 1);
        EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_VERA)) == FACTION_BLUE);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 1;
    }

    /* 10. CH-06 Opening: Franz, Vanessa, Neimi, Colm join pre-prep (+4 allies, BGM1 MUSC transition). */
    {
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH06;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH06)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(EvalOpeningMuscJoinBgmSequence(
            &tr, SONG_SOLVE_THE_RIDDLE, GRADO_MSG_SCN_CH06_JOIN_ENVOYS, GRADO_MSG_UI_NOTICE_CH06_JOIN_ENVOYS) == 1);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 4;
    }

    /* 11. CH-07 TalkFalk: Cormag recruits Falk (+1 ally, BGM2); Amelia active/retired negative controls. */
    {
        const EventScr * scrCormag = FindChapterCharEventScrByPair(GRADO_CHAPTER_CH07, GRADO_CHAR_CORMAG, GRADO_CHAR_FALK);
        const EventScr * scrAmelia = FindChapterCharEventScrByPair(GRADO_CHAPTER_CH07, GRADO_CHAR_AMELIA, GRADO_CHAR_FALK);

        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH07);
        EnsureBlueUnitAlive(GRADO_CHAR_CORMAG);
        GradoCh07_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_CORMAG);
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH07);
        RunEventScr(scrCormag, &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH07_TALK_FALK_CORMAG, 0) == 1);
        EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_FALK)) == FACTION_BLUE);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 1;

        /* Negative control 2: Amelia talks to Falk while Cormag active -> no MUSS/MURE, remains Green. */
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH07);
        EnsureBlueUnitAlive(GRADO_CHAR_CORMAG);
        GradoCh07_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH07);
        RunEventScr(scrAmelia, &tr);
        EXPECT(tr.mussCount == 0 && tr.mureCount == 0);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH07_TALK_FALK_FAIL) == 1);
        EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_FALK)) == FACTION_GREEN);
        sRecruitJoinBgmNegControlsVerified++;

        /* Negative control 3: Amelia talks to Falk while Cormag retired -> no MUSS/MURE, remains Green. */
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH07);
        GradoState_WriteSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH07, 1);
        GradoCh07_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH07);
        RunEventScr(scrAmelia, &tr);
        EXPECT(tr.mussCount == 0 && tr.mureCount == 0);
        EXPECT(CountTextShown(&tr, GRADO_MSG_SCN_CH07_TALK_FALK_FAIL_CORMAG_RETIRED) == 1);
        EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_FALK)) == FACTION_GREEN);
        sRecruitJoinBgmNegControlsVerified++;
    }

    /* 12. CH-08 Opening: Gerik, Marisa, Tethys join pre-prep (+3 allies; SONG_TENSION is ms=1 BGM2). */
    {
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH08;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH08)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(tr.mussInterruptedSong == SONG_TENSION);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH08_JOIN_MERCS, GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS) == 1);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 3;
    }

    /* 13. CH-08 TalkHalric: any Blue recruits Halric (+1 ally, BGM2). */
    {
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH08);
        GradoCh08_InitOpeningState();
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH08);
        RunEventScr(FindChapterCharEventScrByPair(GRADO_CHAPTER_CH08, 0, GRADO_CHAR_HALRIC), &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH08_TALK_HALRIC, 0) == 1);
        EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_HALRIC)) == FACTION_BLUE);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 1;
    }

    /* 14. CH-09 TalkElna (reported bug): any Blue recruits Elna (+1 ally, BGM2). */
    {
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH09);
        GradoCh09_InitOpeningState();
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH09);
        RunEventScr(FindChapterCharEventScrByPair(GRADO_CHAPTER_CH09, 0, GRADO_CHAR_ELNA), &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH09_TALK_ELNA, 0) == 1);
        EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_ELNA)) == FACTION_BLUE);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 1;
    }

    /* 15. CH-09 TalkArtur: any Blue recruits Artur (+1 ally, BGM2). */
    {
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH09);
        GradoCh09_InitOpeningState();
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH09);
        RunEventScr(FindChapterCharEventScrByPair(GRADO_CHAPTER_CH09, 0, GRADO_CHAR_ARTUR), &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH09_TALK_ARTUR, GRADO_MSG_UI_NOTICE_SCN_CH09_TALK_ARTUR) == 1);
        EXPECT(UNIT_FACTION(GetUnitFromCharId(GRADO_CHAR_ARTUR)) == FACTION_BLUE);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 1;
    }

    /* 16. CH-12 Opening: Saleh, Ewan join pre-prep (+2 allies, BGM1 MUSC transition). */
    {
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH12;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH12)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(EvalOpeningMuscJoinBgmSequence(
            &tr, SONG_LYON_ORGAN_ARRANGEMENT, GRADO_MSG_SCN_CH12_JOIN_MAGES, GRADO_MSG_UI_NOTICE_CH12_JOIN_MAGES) == 1);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 2;
    }

    /* 17. CH-13 Opening: Tana joins pre-prep (+1 ally, BGM1 MUSC transition). */
    {
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH13;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH13)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(EvalOpeningMuscJoinBgmSequence(
            &tr, SONG_INDIGNATION, GRADO_MSG_SCN_CH13_JOIN_TANA, GRADO_MSG_UI_NOTICE_CH13_JOIN_TANA) == 1);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 1;
    }

    /* 18. CH-15 Opening: L'Arachel, Dozla join pre-prep (+2 allies, BGM1 MUSC transition). */
    {
        ResetCampaignStart();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH15;
        EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.stopAtPrep = 1;
        RunEventScr(GetChapterEventDataPointer(GRADO_CHAPTER_CH15)->beginningSceneEvents, &tr);
        EXPECT(tr.prepHit == 1);
        EXPECT(EvalOpeningMuscJoinBgmSequence(
            &tr, SONG_SOLVE_THE_RIDDLE, GRADO_MSG_SCN_CH15_JOIN_RAUSTEN, GRADO_MSG_UI_NOTICE_CH15_JOIN_RAUSTEN) == 1);
        sRecruitJoinBgmScriptsVerified++;
        sRecruitJoinBgmAlliesVerified += 2;
    }

    /* Negative controls 4-6: non-recruit enemy persuasion CHAR events emit 0 MUSS/MURE. */
    {
        SetupIsolatedChapterForGoldAudit(CHAPTER_L_3);
        GradoCh03_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_CORMAG);
        InitMapBgmTrace(&tr, CHAPTER_L_3);
        RunEventScr(FindChapterCharEventScrByPair(CHAPTER_L_3, GRADO_CHAR_CORMAG, GRADO_CHAR_NPC_CH03_KAHN), &tr);
        EXPECT(tr.mussCount == 0 && tr.mureCount == 0);
        sRecruitJoinBgmNegControlsVerified++;

        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH07);
        EnsureBlueUnitAlive(GRADO_CHAR_CORMAG);
        GradoCh07_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_CORMAG);
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH07);
        RunEventScr(FindChapterCharEventScrByPair(GRADO_CHAPTER_CH07, GRADO_CHAR_CORMAG, GRADO_CHAR_NPC_CH07_ORAN), &tr);
        EXPECT(tr.mussCount == 0 && tr.mureCount == 0);
        sRecruitJoinBgmNegControlsVerified++;

        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH13);
        EnsureBlueUnitAlive(GRADO_CHAR_CORMAG);
        GradoCh13_InitOpeningState();
        gActiveUnit = GetUnitFromCharId(GRADO_CHAR_CORMAG);
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH13);
        RunEventScr(FindChapterCharEventScrByPair(GRADO_CHAPTER_CH13, GRADO_CHAR_CORMAG, GRADO_CHAR_CH13_WYVERN_OLD), &tr);
        EXPECT(tr.mussCount == 0 && tr.mureCount == 0);
        sRecruitJoinBgmNegControlsVerified++;
    }

    /* Negative controls 7-10: synthetic missing BGM, unbalanced MUSS, missing STAL(33),
     * and MUSS interrupting an ms=0 (BGM1) track MUST all fail closed. */
    {
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH09);
        GradoCh09_InitOpeningState();
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH09);
        RunEventScr(EventScr_NegCtrl_RecruitMissingBgm, &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH09_TALK_ELNA, 0) == 0);
        sRecruitJoinBgmNegControlsVerified++;

        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH09);
        GradoCh09_InitOpeningState();
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH09);
        RunEventScr(EventScr_NegCtrl_RecruitUnbalancedMuss, &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH09_TALK_ELNA, 0) == 0);
        sRecruitJoinBgmNegControlsVerified++;

        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH09);
        GradoCh09_InitOpeningState();
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH09);
        RunEventScr(EventScr_NegCtrl_RecruitMissingStall, &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH09_TALK_ELNA, 0) == 0);
        sRecruitJoinBgmNegControlsVerified++;

        SetupIsolatedChapterForGoldAudit(CHAPTER_L_3);
        GradoCh03_InitOpeningState();
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_MussInterruptsBgm1, &tr);
        EXPECT(tr.mussInterruptedSong == SONG_INDIGNATION);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH03_OPEN_01_TALK, 0) == 0);
        sRecruitJoinBgmNegControlsVerified++;

        /* Negative control 11: EV_CMD_BGMCHANGE_13 (MUSCFAST) starting an ms=0 (BGM1) song stops BGM2. */
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH09);
        GradoCh09_InitOpeningState();
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH09);
        RunEventScr(EventScr_NegCtrl_MuscfastBgm1BeforeMuss, &tr);
        EXPECT(tr.mussInterruptedSong == SONG_INDIGNATION);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH09_TALK_ELNA, 0) == 0);
        sRecruitJoinBgmNegControlsVerified++;

        /* Negative control 12: EV_CMD_BGMCHANGE_13 fade-out sentinel (0x7FFF / SONG_SILENT) stops BGM2. */
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH09);
        GradoCh09_InitOpeningState();
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH09);
        RunEventScr(EventScr_NegCtrl_Bgm13FadeOutBeforeMuss, &tr);
        EXPECT(tr.mussInterruptedSong == 0u);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH09_TALK_ELNA, 0) == 0);
        sRecruitJoinBgmNegControlsVerified++;

        /* Negative control 13: extra MUSCFAST(SONG_SILENT) inside BGM1 opening join fails closed. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = CHAPTER_L_3;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_Bgm13FadeOutInOpening, &tr);
        EXPECT(EvalOpeningMuscJoinBgmSequence(&tr, SONG_INDIGNATION, GRADO_MSG_SCN_CH03_OPEN_01_TALK, 0) == 0);
        sRecruitJoinBgmNegControlsVerified++;

        /* Negative control 14: extra MUSCFAST(SONG_SILENT) inside Knoll ending fails closed. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = CHAPTER_L_2;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        RunEventScr(EventScr_NegCtrl_Bgm13FadeOutInKnollEnding, &tr);
        EXPECT(EvalCh02EndingKnollBgmSequence(&tr, GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_ACTIVE) == 0);
        sRecruitJoinBgmNegControlsVerified++;

        /* Negative control 15: intervening MUSCFAST(SONG_SILENT) inside MUSS..MURE fails closed. */
        SetupIsolatedChapterForGoldAudit(GRADO_CHAPTER_CH09);
        GradoCh09_InitOpeningState();
        InitMapBgmTrace(&tr, GRADO_CHAPTER_CH09);
        RunEventScr(EventScr_NegCtrl_Bgm13InsideMussWindow, &tr);
        EXPECT(EvalRecruitOverrideBgmSequence(&tr, GRADO_MSG_SCN_CH09_TALK_ELNA, 0) == 0);
        sRecruitJoinBgmNegControlsVerified++;
    }

    EXPECT(sRecruitJoinBgmScriptsVerified == 18);
    EXPECT(sRecruitJoinBgmAlliesVerified == 23);
    EXPECT(sRecruitJoinBgmNegControlsVerified == 15);
}

static int sHiddenTreasureOpeningHintsVerified = 0;
static int sHiddenTreasureOpeningHintNegControlsVerified = 0;

static int FindMsgIndexBeforePrep(const struct ExecTrace * tr, u16 msgId)
{
    int i;
    int limit = (tr->prepHit > 0) ? tr->textCountBeforePrep : tr->textCount;

    for (i = 0; i < limit; i++)
        if (tr->textShown[i] == msgId)
            return i;
    return -1;
}

static int EvalPrePrepTreasureHintTrace(const struct ExecTrace * tr, u16 hintMsg, u16 afterNoticeMsg)
{
    int idxNotice;
    int idxHint;

    if (tr == NULL || tr->prepHit != 1)
        return 0;
    idxHint = FindMsgIndexBeforePrep(tr, hintMsg);
    if (idxHint < 0)
        return 0;
    if (afterNoticeMsg != 0)
    {
        idxNotice = FindMsgIndexBeforePrep(tr, afterNoticeMsg);
        if (idxNotice < 0 || idxHint <= idxNotice)
            return 0;
    }
    return 1;
}

static CONST_DATA EventScr EventScr_NegCtrl_Ch08MissingTreasureHint[] = {
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_JOIN_MERCS)
    TEXTEND
    REMA
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS)
    TEXTEND
    REMA
    CALL(EventScr_CommonPrep)
    ENDA
};

static CONST_DATA EventScr EventScr_NegCtrl_Ch08PostPrepTreasureHint[] = {
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_JOIN_MERCS)
    TEXTEND
    REMA
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS)
    TEXTEND
    REMA
    CALL(EventScr_CommonPrep)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT)
    TEXTEND
    REMA
    ENDA
};

/*
 * TC-GRADO-HIDDEN-TREASURE-HINT-001 (#729):
 * Probe all 22 compiled chapter event groups to discover every chapter with
 * Thief-guaranteed hidden-treasure AREA events, and prove each such chapter
 * plays its hidden-treasure + thief-search opening dialogue strictly before
 * CALL(EventScr_CommonPrep).
 */
static void RunCompiledHiddenTreasureOpeningHintsContract(void)
{
    static const u8 kAll22Chapters[22] = {
        CHAPTER_L_PROLOGUE,     CHAPTER_L_1,            CHAPTER_L_2,
        CHAPTER_L_3,            CHAPTER_L_4,            GRADO_CHAPTER_CH05,
        GRADO_CHAPTER_CH05X,    GRADO_CHAPTER_CH06,     GRADO_CHAPTER_CH07,
        GRADO_CHAPTER_CH08,     GRADO_CHAPTER_CH09,     GRADO_CHAPTER_CH10,
        GRADO_CHAPTER_CH11,     GRADO_CHAPTER_CH12,     GRADO_CHAPTER_CH13,
        GRADO_CHAPTER_CH14,     GRADO_CHAPTER_CH15,     GRADO_CHAPTER_CH16,
        GRADO_CHAPTER_CH17,     GRADO_CHAPTER_CH18,     GRADO_CHAPTER_CH18X,
        GRADO_CHAPTER_CHFINAL,
    };
    int ci;
    int savedRn = sTestNextRn100;
    int hiddenTreasureChapters = 0;
    int ch08HiddenAreas = 0;
    struct ExecTrace tr;

    sHiddenTreasureOpeningHintsVerified = 0;
    sHiddenTreasureOpeningHintNegControlsVerified = 0;

    for (ci = 0; ci < 22; ci++)
    {
        u8 ch = kAll22Chapters[ci];
        const struct ChapterEventGroup * grp = GetChapterEventDataPointer(ch);
        const EventListScr * mev;
        int chapterHiddenAreas = 0;

        EXPECT(grp != NULL);
        mev = grp->miscBasedEvents;
        while (mev != NULL && (mev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
        {
            if ((mev[0] & 0xFFFFu) == EVT_LIST_CMD_AREA)
            {
                u16 flg = (u16)((mev[0] >> 16) & 0xFFFFu);
                const EventScr * scr = (const EventScr *)(uintptr_t)mev[1];
                if (flg != 0 && scr != NULL)
                {
                    struct Unit * amelia;
                    int nonThiefMissedAndRearmed = 0;
                    int thiefFoundItem = 0;

                    ResetCampaignStart();
                    gPlaySt.chapterIndex = ch;
                    EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
                    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
                    EXPECT(amelia != NULL);
                    amelia->pClassData = GetClassData(CLASS_RECRUIT);
                    amelia->lck = 0;
                    memset(amelia->items, 0, sizeof(amelia->items));
                    gActiveUnit = amelia;
                    sTestNextRn100 = 99;

                    /* Pass 1: non-thief with Lck=0 and RN=99 misses and clears flag to re-arm AREA. */
                    SetFlag(flg);
                    memset(&tr, 0, sizeof(tr));
                    tr.mnc2Target = -1;
                    RunEventScr(scr, &tr);
                    nonThiefMissedAndRearmed = (!CheckFlag(flg) && tr.itemsGiven == 0);

                    /* Pass 2: CLASS_THIEF with Lck=0 and RN=99 finds hidden item at 100% and keeps flag set. */
                    amelia->pClassData = GetClassData(CLASS_THIEF);
                    memset(amelia->items, 0, sizeof(amelia->items));
                    SetFlag(flg);
                    memset(&tr, 0, sizeof(tr));
                    tr.mnc2Target = -1;
                    RunEventScr(scr, &tr);
                    thiefFoundItem = (CheckFlag(flg) && tr.itemsGiven == 1);

                    if (nonThiefMissedAndRearmed && thiefFoundItem)
                        chapterHiddenAreas++;
                }
            }
            mev += 3;
        }

        if (chapterHiddenAreas > 0)
        {
            hiddenTreasureChapters++;
            EXPECT(ch == GRADO_CHAPTER_CH08);
            ch08HiddenAreas = chapterHiddenAreas;

            /* Positive control: CH-08 opening plays SCN-CH08-OPEN-TREASURE-HINT after join notice
             * and strictly before CALL(EventScr_CommonPrep). */
            ResetCampaignStart();
            gPlaySt.chapterIndex = ch;
            EnsureBlueUnitAlive(GRADO_CHAR_AMELIA);
            memset(&tr, 0, sizeof(tr));
            tr.mnc2Target = -1;
            tr.stopAtPrep = 1;
            RunEventScr(grp->beginningSceneEvents, &tr);
            EXPECT(EvalPrePrepTreasureHintTrace(
                &tr,
                GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT,
                GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS) == 1);
            EXPECT(GetUnitFromCharId(GRADO_CHAR_GERIK) != NULL);
            sHiddenTreasureOpeningHintsVerified++;
        }
    }

    sTestNextRn100 = savedRn;
    EXPECT(hiddenTreasureChapters == 1);
    EXPECT(ch08HiddenAreas == 5);

    /* Negative control 1: opening script omitting GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT fails closed. */
    memset(&tr, 0, sizeof(tr));
    tr.mnc2Target = -1;
    tr.stopAtPrep = 1;
    RunEventScr(EventScr_NegCtrl_Ch08MissingTreasureHint, &tr);
    EXPECT(tr.prepHit == 1);
    EXPECT(EvalPrePrepTreasureHintTrace(
        &tr,
        GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT,
        GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS) == 0);
    sHiddenTreasureOpeningHintNegControlsVerified++;

    /* Negative control 2: hint placed AFTER CALL(EventScr_CommonPrep) fails pre-prep contract closed
     * (even when the script runs past Prep Screen with stopAtPrep == 0). */
    memset(&tr, 0, sizeof(tr));
    tr.mnc2Target = -1;
    tr.stopAtPrep = 0;
    RunEventScr(EventScr_NegCtrl_Ch08PostPrepTreasureHint, &tr);
    EXPECT(tr.prepHit == 1);
    EXPECT(tr.textCount > tr.textCountBeforePrep);
    EXPECT(EvalPrePrepTreasureHintTrace(
        &tr,
        GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT,
        GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS) == 0);
    sHiddenTreasureOpeningHintNegControlsVerified++;

    EXPECT(sHiddenTreasureOpeningHintsVerified == 1);
    EXPECT(sHiddenTreasureOpeningHintNegControlsVerified == 2);
}

int main(void)
{
    int i;

    RunPathA_Full22Chapters();
    RunPathB_20ChaptersRetreatMatrix();
    RunPathC_FourDirectionsAndFullTables();
    RunArmoryShoppingPlanRegressions();
    RunCompiledAllChaptersGoldRewardContract();
    RunCompiledMidMapEnemyFocusContract();
    RunCompiledAllChaptersDestPosMarkerContract();
    RunCompiledAllCharactersDefeatQuotesContract();
    RunCompiledReturningJoinScenesContract();
    RunCompiledAllChaptersReinforceWarnConsistencyContract();
    RunCompiledAllChaptersVisibleCursorContract();
    RunCompiledAllRecruitJoinBgmContract();
    RunCompiledHiddenTreasureOpeningHintsContract();

    printf("{\n");
    printf("  \"status\": \"ok\",\n");
    printf("  \"release_qualification_status\": \"alpha-only-not-distributable\",\n");
    printf("  \"path_a_full_22_chapters\": {\n");
    printf("    \"chapters_cleared\": 22,\n");
    printf("    \"optional_chapters_cleared\": [\"CH-05X\", \"CH-18X\"],\n");
    printf("    \"playable_roster_recruited\": %d,\n", sPathARosterRecruited);
    printf("    \"ch18_gold\": %u,\n", (unsigned)sPathACh18Gold);
    printf("    \"final_gold\": %u,\n", (unsigned)sPathAFinalGold);
    printf("    \"shops_verified\": %d,\n", sPathAShopsVerified);
    printf("    \"scripted_chests_verified\": %d,\n", sPathAChestsVerified);
    printf("    \"villages_closed_via_event\": %d,\n", sPathAVillagesClosedViaEvent);
    printf("    \"village_closure_neg_controls_passed\": %d,\n", sVillageClosureNegControlsPassed);
    printf("    \"ending_overlays_verified\": %d,\n", sPathAEndingOverlays);
    printf("    \"paired_ending_cards\": %d,\n", sPathAPairedCards);
    printf("    \"solo_ending_cards\": %d\n", sPathASoloCards);
    printf("  },\n");
    printf("  \"path_b_20_chapters_retreat_matrix\": {\n");
    printf("    \"chapters_cleared\": %d,\n", sPathBChaptersCleared);
    printf("    \"optional_chapters_skipped\": [\"CH-05X\", \"CH-18X\"],\n");
    printf("    \"final_gold\": %u,\n", (unsigned)sPathBFinalGold);
    printf("    \"core_axes_retired\": 4,\n");
    printf("    \"falk_cleanly_skipped_without_cormag\": %s,\n", sPathBFalkSkipped ? "true" : "false");
    printf("    \"ch15_natasha_knoll_absent_verified\": %s,\n", sPathBCh15BothAbsent ? "true" : "false");
    printf("    \"retreat_overlays_emitted\": %d,\n", sPathBRetreatOverlays);
    printf("    \"paired_card_disqualified_on_death\": %s,\n", sPathBPairedDisqualified ? "true" : "false");
    printf("    \"ordinary_permadeath_epitaphs_verified\": %d,\n", sPathBDeadEpitaphs);
    printf("    \"bwl_sram_roundtrip_verified\": %s,\n", sBwlSramRoundtripVerified ? "true" : "false");
    printf("    \"bwl_sram_zero_neg_control\": %s,\n", sBwlSramZeroNegControl ? "true" : "false");
    printf("    \"amelia_gameover_neg_control\": %s,\n", sPathBAmeliaGameOverNegControl ? "true" : "false");
    printf("    \"amelia_gameover_via_defeat_talk\": %s,\n", sPathBAmeliaGameOverNegControl ? "true" : "false");
    printf("    \"defeat_talk_non_lord_neg_control\": %s\n", sDefeatTalkNonLordNegControl ? "true" : "false");
    printf("  },\n");
    printf("  \"path_c_four_directions\": {\n");
    printf("    \"directions_verified\": %d,\n", sPathCDirectionsVerified);
    printf("    \"no_fifth_ending_verified\": %s\n", sPathCNoFifthEnding ? "true" : "false");
    printf("  },\n");
    printf("  \"production_trigger_clears\": %d,\n", sProductionTriggerClears);
    printf("  \"trigger_negative_controls_passed\": %d,\n", sTriggerNegControlsPassed);
    printf("  \"support_chains_verified\": %d,\n", sSupportChainsVerified);
    printf("  \"support_conversations_verified\": %d,\n", sSupportConversationsVerified);
    printf("  \"ending_scenes_total\": %d,\n", sEndingScenesTotal);
    printf("  \"armory_shop_plan_verified\": %s,\n", sArmoryShopPlanVerified ? "true" : "false");
    printf("  \"armory_zero_owned_final_elixirs\": %d,\n", sArmoryZeroOwnedFinalElixirs);
    printf("  \"armory_one_owned_final_elixirs\": %d,\n", sArmoryOneOwnedFinalElixirs);
    printf("  \"compiled_gold_reward_paths_verified\": %d,\n", sCompiledGoldRewardPathsVerified);
    printf("  \"transitive_double_pay_neg_control_passed\": %s,\n", sTransitiveDoublePayNegControlPassed ? "true" : "false");
    printf("  \"midmap_enemy_focus_events_verified\": %d,\n", sMidMapEnemyFocusEventsVerified);
    printf("  \"chapter_destpos_markers_verified\": %d,\n", sChapterDestPosMarkersVerified);
    printf("  \"chapter_destpos_neg_control_passed\": %s,\n", sChapterDestPosNegControlPassed ? "true" : "false");
    printf("  \"defeat_talk_playable_matrix_verified\": %d,\n", sDefeatTalkPlayableMatrixVerified);
    printf("  \"defeat_talk_named_officers_verified\": %d,\n", sDefeatTalkNamedOfficersVerified);
    printf("  \"defeat_talk_neg_control_passed\": %s,\n", sDefeatTalkNegControlPassed ? "true" : "false");
    printf("  \"returning_join_chapters_verified\": %d,\n", sReturningJoinChaptersVerified);
    printf("  \"returning_join_skip_chapters_verified\": %d,\n", sReturningJoinSkipChaptersVerified);
    printf("  \"returning_join_allies_verified\": %d,\n", sReturningJoinAlliesVerified);
    printf("  \"returning_join_neg_controls_passed\": %d,\n", sReturningJoinNegControlsPassed);
    printf("  \"reinforce_warn_checks_verified\": %d,\n", sReinforceWarnChecksVerified);
    printf("  \"reinforce_warn_neg_controls_verified\": %d,\n", sReinforceWarnNegControlsVerified);
    printf("  \"opening_map_sprites_chapters_verified\": %d,\n", sOpeningMapSpritesChaptersVerified);
    printf("  \"visible_cursor_sites_verified\": %d,\n", sVisibleCursorSitesVerified);
    printf("  \"visible_cursor_neg_controls_verified\": %d,\n", sVisibleCursorNegControlsVerified);
    printf("  \"recruit_join_bgm_scripts_verified\": %d,\n", sRecruitJoinBgmScriptsVerified);
    printf("  \"recruit_join_bgm_allies_verified\": %d,\n", sRecruitJoinBgmAlliesVerified);
    printf("  \"recruit_join_bgm_neg_controls_verified\": %d,\n", sRecruitJoinBgmNegControlsVerified);
    printf("  \"hidden_treasure_opening_hints_verified\": %d,\n", sHiddenTreasureOpeningHintsVerified);
    printf("  \"hidden_treasure_opening_hint_neg_controls_verified\": %d,\n", sHiddenTreasureOpeningHintNegControlsVerified);
    printf("  \"chapters\": [\n");
    for (i = 0; i < 22; i++)
    {
        printf("    {\"chapter\": \"%s\", \"chapter_index\": %d, \"internal_name\": \"%s\", "
               "\"main\": %s, \"retreat\": %s, \"state\": %s, \"mnc2_next\": %d, "
               "\"gold_after\": %u, \"blue_roster\": %d, \"save_load_valid\": %s, "
               "\"title_wm_id\": %d, \"map_changes_valid\": %s}%s\n",
               sChReports[i].name, sChReports[i].chapterIndex, sChReports[i].internalName,
               sChReports[i].mainPass ? "true" : "false",
               sChReports[i].retreatPass ? "true" : "false",
               sChReports[i].statePass ? "true" : "false",
               sChReports[i].mnc2Next, (unsigned)sChReports[i].goldAfter,
               sChReports[i].blueRosterCount,
               sChReports[i].saveLoadValid ? "true" : "false",
               sChReports[i].titleWmId,
               sChReports[i].mapChangesValid ? "true" : "false",
               (i + 1 < 22) ? "," : "");
    }
    printf("  ],\n");
    printf("  \"tests\": [\"TEST-CH00-MAIN\", \"TEST-CHFINAL-MAIN\", \"TEST-SUPPORT-ALL\", \"TEST-END-ALL\", \"TEST-ECONOMY\"]\n");
    printf("}\n");
    return 0;
}
