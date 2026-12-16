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
#include "bmunit.h"
#include "chap_title.h"
#include "chapterdata.h"
#include "cp_common.h"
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
#include "worldmap.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "constants/terrains.h"
#include "constants/worldmap.h"
#include "EAstdlib.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_ending_rules.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"

/* Real generated Grado support & character tables (26 playable owners, 44 pairs). */
#include "grado_m11_generated_tables.inc"

/* Production symbols from linked Grado providers and FE8 core sources */
extern const u16 gGradoCompiledSaveCompatEpoch;
extern struct CharacterEndingEnt CONST_DATA gCharacterEndings_Eirika[];
extern struct CharacterEndingEnt * CONST_DATA gCharacterEndingsByRoute[];
extern struct SupportTalkEnt CONST_DATA gSupportTalkList[];
extern int GetPidDefeatType(int pid);
extern void EndingBattleInitText(struct EndingBattleTextProc * proc);
extern void LoadNextCharacterEnding(struct CharacterEndingProc * proc);
extern int GradoChapterTitle_RenderToBuffer(u32 * dst64Tiles, u32 titleId);
extern int GetChapterTitleWM(struct PlaySt * chapterData);
extern u32 GetBattleMapKind(void);
extern s8 CanUnitSeize(struct Unit * unit);
extern bool IsCharacterForceDeployed_(u16 pid);
extern void DisplayDefeatTalkForPid(u8 pid);
extern void StartAvailableChestTileEvent(s8 x, s8 y);

extern const u8 * const gMsgTable[];
extern const u32 gMsgHuffmanTable[];
extern const u32 * const gMsgHuffmanTableRoot;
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

static struct UnitUsageStats sHostBwlStats[0x100];
static u8 sTestBmMapUnitRows[24][24];
static u8 * sTestBmMapUnitPtrs[24];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[24][24];
static u8 * sTestBmMapTerrainPtrs[24];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
static u16 sTestBmMapBaseTileRows[24][24];
static u16 * sTestBmMapBaseTilePtrs[24];
u16 ** gBmMapBaseTiles = sTestBmMapBaseTilePtrs;
struct Vec2 gBmMapSize = { 24, 24 };

static u8 sTestSram[CART_SRAM_SIZE];
static const struct ClassData sEmptyClass = { 0 };
static u16 sTestConvoyItems[200];
static int sTestGameClock = 30300;
static u32 sTestEventSlotCounter = 0u;
static char sHostMsgBuf[2048];
static int sLastProcGotoLabel = -1;
static int sTileChangeCallCount = 0;
static int sLastTileChangeId = -1;
static int sAutoExecCalledEvent = 0;
static int sGameOverEventCalled = 0;
static u32 sEvBits = 0u;
static int sForcedTileCmd = 0;

static int sMenuQueue[64];
static int sMenuQueueLen = 0;
static int sMenuQueuePos = 0;
static int sMenusOpenedCount = 0;
static int sMenusOpenedWhileNoSkip = 0;

static void FailTest(const char * msg, int line)
{
    fprintf(stderr, "M11 FAIL (line %d): %s\n", line, msg);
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
    EXPECT(n >= 0 && n <= 64);
    sMenuQueueLen = n;
    sMenuQueuePos = 0;
    for (i = 0; i < n; i++)
        sMenuQueue[i] = actions[i];
}

int WMLoc_GetChapterId(int nodeId)
{
    switch (nodeId)
    {
        case WM_NODE_ZahaWoods:    return CHAPTER_L_4;
        case WM_NODE_AdlasPlains:  return CHAPTER_L_6;
        case WM_NODE_TerazPlateau: return CHAPTER_E_10;
        case WM_NODE_HamillCanyon: return CHAPTER_E_13;
        case WM_NODE_Bethroen:     return CHAPTER_E_12;
        case WM_NODE_NarubeRiver:  return CHAPTER_E_17;
        case WM_NODE_NelerasPeak:  return CHAPTER_E_18;
        default:                   return -1;
    }
}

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
    {
        unit->maxHP = (s8)(unit->maxHP + levelCount);
        unit->curHP = unit->maxHP;
        unit->pow = (s8)(unit->pow + levelCount);
    }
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
struct UnitUsageStats * GetPidStats(u8 pid) { return &sHostBwlStats[pid]; }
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

/* Track EV_STATE_NOSKIP active during StartMenu (for TEST-SKIP-SAFE choice lock proof!) */
static int sInterpreterNoSkip = 0;

struct MenuProc * StartMenu(const struct MenuDef * d, ProcPtr p)
{
    (void)p;
    sMenusOpenedCount++;
    if (sInterpreterNoSkip)
        sMenusOpenedWhileNoSkip++;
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
void CallBattleQuoteEventInBattle(u16 m) { (void)m; }
void EventEngine_CreateBattle(const u16 * ev) { (void)ev; }
void ExpansionBgm_Start(int s, struct MusicPlayerInfo * p) { (void)s; (void)p; }
void PlaySoundEffect(int id) { (void)id; }
void SetBlendConfig(u16 e, u8 a, u8 b, u8 y) { (void)e; (void)a; (void)b; (void)y; }
bool IsUnitMagicSealed(struct Unit * u) { (void)u; return FALSE; }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
void SetCursorMapPosition(int x, int y) { gBmSt.playerCursor.x = (s16)x; gBmSt.playerCursor.y = (s16)y; }
int Div(int a, int b) { return b != 0 ? (a / b) : 0; }
void CpuSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void CpuFastSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void Decompress(void const * s, void * d) { (void)s; (void)d; }
int BattleEventEngineExists(void) { return 0; }
void CopyToPaletteBuffer(const void * s, int b, int sz) { (void)s; (void)b; (void)sz; }
void RefreshAllies(void) {}
void RefreshTerrainBmMap(void) {}
int NextRN_100(void) { return 50; }
void CallChestOpeningEvent(u16 id, u16 item) { (void)id; (void)item; }
void CallGameOverEvent(void) { sGameOverEventCalled++; SetFlag(EVFLAG_GAMEOVER); }
CONST_DATA EventScr EventScr_GameOver[] = { ENDA };
CONST_DATA EventListScr EventScr_CommonPrep[] = { ENDA };
CONST_DATA EventListScr EventScr_SkirmishCommonEnd[] = { ENDA };

int __real_GetAvailableTileEventCommand(s8 x, s8 y);
int __wrap_GetAvailableTileEventCommand(s8 x, s8 y)
{
    if (sForcedTileCmd != 0)
        return sForcedTileCmd;
    return __real_GetAvailableTileEventCommand(x, y);
}

void CallTileChangeEvent(u16 id)
{
    const struct MapChange * mc = (const struct MapChange *)GetChapterMapChangesPointer(gPlaySt.chapterIndex);
    sTileChangeCallCount++;
    sLastTileChangeId = (int)id;
    EXPECT(mc != NULL);
    while (mc->id >= 0)
    {
        if ((u16)mc->id == id && mc->data != NULL)
        {
            const u16 * tileIt = (const u16 *)mc->data;
            int dy, dx;
            for (dy = 0; dy < mc->ySize; dy++)
                for (dx = 0; dx < mc->xSize; dx++)
                {
                    u16 tv = *tileIt++;
                    if (tv != 0 && mc->yOrigin + dy < 24 && mc->xOrigin + dx < 24)
                    {
                        sTestBmMapBaseTileRows[mc->yOrigin + dy][mc->xOrigin + dx] = tv;
                        if (tv == 0x0004u)
                            sTestBmMapTerrainRows[mc->yOrigin + dy][mc->xOrigin + dx] = TERRAIN_CHEST_EMPTY;
                        else if (tv == 0x0080u)
                            sTestBmMapTerrainRows[mc->yOrigin + dy][mc->xOrigin + dx] = TERRAIN_VILLAGE_CLOSED;
                    }
                }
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
 * Real EventScr Bytecode Interpreter with Exact Event10_ModifyEvBit
 * START-Skip Semantics (TEST-SKIP-SAFE)
 * ========================================================================= */
struct ExecTrace
{
    int textShownCount;
    int textSkippedCount;
    int evbitLocksEntered;
    int evbitLocksCleared;
    int skipBlockedByLock;
    int mnc2Target;
    int hitCredits;
    int gameOverHit;
    int itemsGiven;
    int startSkipArmed;
    int skippingActive;
    int noSkipLocked;
};

static void RunEventScrEx(const EventScr * scr, struct ExecTrace * tr);

void CallEvent(const u16 * ev, u8 t)
{
    (void)t;
    if (sAutoExecCalledEvent && ev != NULL)
    {
        struct ExecTrace subTr;
        memset(&subTr, 0, sizeof(subTr));
        subTr.mnc2Target = -1;
        RunEventScrEx((const EventScr *)ev, &subTr);
    }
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
        if (op == EV_CMD_END && (sub == EVSUBCMD_ENDA || sub == EVSUBCMD_ENDB)) break;
        p += words;
    }
    return NULL;
}

static void RunEventScrEx(const EventScr * scr, struct ExecTrace * tr)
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

        /* Simulate player holding/pressing START on every step when startSkipArmed */
        if (tr->startSkipArmed)
        {
            if (tr->noSkipLocked)
                tr->skipBlockedByLock++;
            else
                tr->skippingActive = 1;
        }
        sInterpreterNoSkip = tr->noSkipLocked;

        if (op == EV_CMD_END && (sub == EVSUBCMD_ENDA || sub == EVSUBCMD_ENDB))
            break;
        else if (op == EV_CMD_EVBITMODIFY)
        {
            /* Exact src/eventscr.c:Event10_ModifyEvBit semantics */
            if (tr->skippingActive && arg0 != 0)
                tr->skippingActive = 0;
            if (arg0 == 0)
            {
                if (tr->noSkipLocked)
                    tr->evbitLocksCleared++;
                tr->noSkipLocked = 0;
            }
            else if (arg0 == 1)
            {
                tr->noSkipLocked = 1;
                tr->evbitLocksEntered++;
            }
            sInterpreterNoSkip = tr->noSkipLocked;
            p += words;
        }
        else if (op == EV_CMD_LABEL
                 || op == EV_CMD_BGMCHANGE_12 || op == EV_CMD_BGMCHANGE_13
                 || op == EV_CMD_BGMOVERWRITE || op == EV_CMD_BGMVOLUMECHANGE
                 || op == EV_CMD_FADE || op == EV_CMD_COLORFADE
                 || op == EV_CMD_SETTEXTTYPE || op == EV_CMD_STALL
                 || op == EV_CMD_CLEARSCREEN || op == EV_CMD_PLAYSE
                 || op == EV_CMD_EARTHQUAKE || op == EV_CMD_CAMERACONTROL
                 || op == EV_CMD_SHOWBG || op == EV_CMD_CLEARTEXTBOX
                 || op == EV_CMD_DISPLAYCURSOR || op == EV_CMD_MOVE_CURSOR
                 || op == EV_CMD_CONTINUETEXT || op == EV_CMD_DISPLAYFACE
                 || op == EV_CMD_MOVEFACE || op == EV_CMD_CHANGEWEATHER
                 || op == EV_CMD_CHANGEFOGVISION || op == EV_CMD_CHANGE_PAL
                 || op == EV_CMD_MOVEUNIT || op == EV_CMD_ENUN
                 || op == EV_CMD_DISPLAYPOPUP || op == EV_CMD_PREPSCREEN)
        {
            p += words;
        }
        else if (op == EV_CMD_LOADUNIT)
        {
            const struct UnitDefinition * defs = (const struct UnitDefinition *)(uintptr_t)p[1];
            if (defs != NULL)
                LoadUnits(defs);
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
            {
                sEvBits &= ~(1u << arg0);
                if (arg0 == 2)
                    tr->skippingActive = 0;
            }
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
            else
            {
                RunEventScrEx(target, tr);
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
            fn(NULL);
            p += words;
        }
        else if (op == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            if (tr->skippingActive)
                tr->textSkippedCount++;
            else
                tr->textShownCount++;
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
            if (recipient != NULL && gEventSlots[EVT_SLOT_3] != 0)
                UnitAddItem(recipient, (int)MakeNewItem((int)gEventSlots[EVT_SLOT_3]));
            tr->itemsGiven++;
            p += words;
        }
        else if (op == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC2)
        {
            tr->mnc2Target = (int)arg0;
            p += words;
        }
        else if (op == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC4)
        {
            tr->hitCredits = 1;
            p += words;
        }
        else
        {
            fprintf(stderr, "M11 unsupported EventScr opcode 0x%02X sub 0x%X\n", op, sub);
            FailTest("unsupported EventScr opcode", __LINE__);
        }
    }
    sInterpreterNoSkip = 0;
    EXPECT(steps < 2048);
}

static const EventScr * FindTurnEvent(u8 ch, u8 turn, u8 faction)
{
    const struct ChapterEventGroup * eg = GetChapterEventDataPointer(ch);
    const EventListScr * p;
    int guard = 0;
    EXPECT(eg != NULL && eg->turnBasedEvents != NULL);
    p = eg->turnBasedEvents;
    while (guard++ < 128)
    {
        u32 w0 = (u32)p[0];
        u16 cmd = (u16)(w0 & 0xFFFFu);
        if (cmd == 0)
            break;
        if (cmd == EVT_LIST_CMD_TURN)
        {
            const EventScr * scr = (const EventScr *)(uintptr_t)p[1];
            u32 w2 = (u32)p[2];
            u8 t = (u8)(w2 & 0xFFu);
            u8 fac = (u8)((w2 >> 16) & 0xFFu);
            if (t == turn && fac == faction)
                return scr;
            p += 3;
        }
        else
        {
            p += 3;
        }
    }
    return NULL;
}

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
    memset(sHostBwlStats, 0, sizeof(sHostBwlStats));
    memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
    gActiveUnit = NULL;
    sMenuQueueLen = 0;
    sMenuQueuePos = 0;
    sMenusOpenedCount = 0;
    sMenusOpenedWhileNoSkip = 0;
    sLastProcGotoLabel = -1;
    sTileChangeCallCount = 0;
    sLastTileChangeId = -1;
    sAutoExecCalledEvent = 0;
    sGameOverEventCalled = 0;
    sEvBits = 0u;
    sForcedTileCmd = 0;

    for (y = 0; y < 24; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
        sTestBmMapBaseTilePtrs[y] = sTestBmMapBaseTileRows[y];
        memset(sTestBmMapUnitRows[y], 0, sizeof(sTestBmMapUnitRows[y]));
        memset(sTestBmMapTerrainRows[y], TERRAIN_PLAINS, sizeof(sTestBmMapTerrainRows[y]));
        memset(sTestBmMapBaseTileRows[y], 0, sizeof(sTestBmMapBaseTileRows[y]));
    }

    InitUnits();
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    gPlaySt.chapterModeIndex = CHAPTER_MODE_COMMON;
    gPlaySt.config.controller = 1;
    gPlaySt.partyGoldAmount = 0;
    ResetPermanentFlags();
    EXPECT(CheckFlag(GRADO_INTERNAL_GUIDE_TRUTH) == 1);
    EXPECT(GradoState_ValidateCampaign() == GRADO_ALLOCATION_VALID);
}

static int CountBlueUnitsAll(void)
{
    int i, c = 0;
    for (i = 1; i < FACTION_GREEN; i++)
        if (UNIT_IS_VALID(GetUnit(i))) c++;
    return c;
}

static void SimulateCoreRetreat(u8 pid)
{
    struct Unit * u = GetUnitFromCharId(pid);
    EXPECT(u != NULL);
    DisplayDefeatTalkForPid(pid);
    u->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
    EXPECT(sGameOverEventCalled == 0);
}

static void SimulateOrdinaryPermadeath(u8 pid, u8 deathCh)
{
    struct Unit * u = GetUnitFromCharId(pid);
    EXPECT(u != NULL);
    EXPECT(GetPidDefeatType(pid) == DEFEAT_DIED);
    DisplayDefeatTalkForPid(pid);
    u->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    sHostBwlStats[pid].deathLoc = deathCh;
    sHostBwlStats[pid].deathSkirm = 0;
    EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
    EXPECT(sGameOverEventCalled == 0);
}

static int RunCharacterEndingsCount(int * outPaired, int * outSolo)
{
    struct CharacterEndingProc proc;
    struct EndingBattleTextProc textProc;
    int paired = 0, solo = 0, safety = 0;

    memset(&proc, 0, sizeof(proc));
    proc.pCharacterEnding = gCharacterEndingsByRoute[0];
    proc.pCharacterEndingBkp = gCharacterEndingsByRoute[0];
    for (;;)
    {
        EXPECT(safety++ < 128);
        sLastProcGotoLabel = -1;
        LoadNextCharacterEnding(&proc);
        if (sLastProcGotoLabel == 100)
            break;
        memset(&textProc, 0, sizeof(textProc));
        textProc.pCharacterEnding = proc.pCharacterEnding;
        textProc.unitA = proc.unitA;
        textProc.unitB = proc.unitB;
        EndingBattleInitText(&textProc);
        EXPECT(textProc.str != NULL && textProc.str[0] != '\0');
        if (proc.pCharacterEnding->type == CHARACTER_ENDING_PAIRED)
            paired++;
        else if (proc.pCharacterEnding->type == CHARACTER_ENDING_SOLO)
            solo++;
    }
    if (outPaired) *outPaired = paired;
    if (outSolo) *outSolo = solo;
    return paired + solo;
}

/* =========================================================================
 * SUITE 1: TEST-SKIP-SAFE (All 22 Chapters + All 10 Irreversible Choices!)
 * ========================================================================= */
static int sSkipChaptersVerified = 0;
static int sSkipChoiceLocksVerified = 0;
static int sSkipTotalTextSkipped = 0;
static int sSkipTotalBlockedSteps = 0;
static u32 sSkipMandatoryEndingGold = 0;

static void RunSuite1_SkipSafeAll22Chapters(void)
{
    static const enum GradoStateSymbol kClearFlags[22] = {
        GRADO_FLAG_CH00_CLEAR, GRADO_FLAG_CH01_CLEAR, GRADO_FLAG_CH02_CLEAR,
        GRADO_FLAG_CH03_CLEAR, GRADO_FLAG_CH04_CLEAR, GRADO_FLAG_CH05_CLEAR,
        GRADO_FLAG_CH05X_CLEAR, GRADO_FLAG_CH06_CLEAR, GRADO_FLAG_CH07_CLEAR,
        GRADO_FLAG_CH08_CLEAR, GRADO_FLAG_CH09_CLEAR, GRADO_FLAG_CH10_CLEAR,
        GRADO_FLAG_CH11_CLEAR, GRADO_FLAG_CH12_CLEAR, GRADO_FLAG_CH13_CLEAR,
        GRADO_FLAG_CH14_CLEAR, GRADO_FLAG_CH15_CLEAR, GRADO_FLAG_CH16_CLEAR,
        GRADO_FLAG_CH17_CLEAR, GRADO_FLAG_CH18_CLEAR, GRADO_FLAG_CH18X_CLEAR,
        GRADO_FLAG_FINAL_CLEAR,
    };
    const int kChooseOpt1Confirm[2] = { 1, 0 }; /* 2nd choice + Yes */
    const int kChooseDualConfirm[4] = { 1, 0, 1, 0 }; /* Med LIMITED + Yes, Data JOINT + Yes */
    const int kChooseDirCentral[2]  = { 0, 0 }; /* CENTRAL + Yes */
    struct ExecTrace tr;
    u16 val = 0;
    int ch;

    ResetCampaignStart();

    for (ch = 0; ch < 22; ch++)
    {
        const struct ChapterEventGroup * eg = GetChapterEventDataPointer((u8)ch);
        int menusBefore = sMenusOpenedCount;
        int lockedMenusBefore = sMenusOpenedWhileNoSkip;
        gPlaySt.chapterIndex = (u8)ch;
        ClearNonBlueUnits();
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));

        /* 1. Opening scene under active START-skip MUST initialize state & never stay no-skip locked! */
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.startSkipArmed = 1;
        RunEventScrEx(eg->beginningSceneEvents, &tr);
        EXPECT(tr.noSkipLocked == 0);
        sSkipTotalTextSkipped += tr.textSkippedCount;
        EXPECT(GetUnitFromCharId(GRADO_CHAR_AMELIA) != NULL);

        /* 2. Chapter-specific pre-ending triggers & CH-02 Turn 2 choice prompt under START-skip */
        if (ch == CHAPTER_L_2)
        {
            const EventScr * t2 = FindTurnEvent(CHAPTER_L_2, 2, FACTION_BLUE);
            EXPECT(t2 != NULL);
            QueueMenus(kChooseOpt1Confirm, 2);
            memset(&tr, 0, sizeof(tr));
            tr.mnc2Target = -1;
            tr.startSkipArmed = 1;
            RunEventScrEx(t2, &tr);
            EXPECT(tr.evbitLocksEntered >= 1);
            EXPECT(tr.evbitLocksCleared >= 1);
            EXPECT(tr.noSkipLocked == 0);
            EXPECT(tr.skipBlockedByLock > 0);
            EXPECT(sMenusOpenedCount > menusBefore);
            EXPECT(sMenusOpenedWhileNoSkip > lockedMenusBefore);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID
                   && val == GRADO_LEGITIMACY_COUNCIL);
            sSkipChoiceLocksVerified++;
            sSkipTotalBlockedSteps += tr.skipBlockedByLock;
        }
        else if (ch == GRADO_CHAPTER_CH05)
        {
            /* Unlock CH-05X via chest event under START-skip! */
            gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            memset(&tr, 0, sizeof(tr));
            tr.mnc2Target = -1;
            tr.startSkipArmed = 1;
            RunEventScrEx(EventScr_GradoCh05_OpenLyonBox, &tr);
            EXPECT(GradoCh05_IsCh05xUnlocked() == 1);
        }
        else if (ch == GRADO_CHAPTER_CH06 || ch == GRADO_CHAPTER_CH08
                 || ch == GRADO_CHAPTER_CH10 || ch == GRADO_CHAPTER_CH13
                 || ch == GRADO_CHAPTER_CH14)
        {
            QueueMenus(kChooseOpt1Confirm, 2);
        }
        else if (ch == GRADO_CHAPTER_CH11)
        {
            struct Unit * wagon = GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON);
            EXPECT(wagon != NULL);
            wagon->xPos = 18;
            wagon->yPos = 6;
            gActiveUnit = wagon;
            GradoCh11_CheckGrainDelivered();
            QueueMenus(kChooseOpt1Confirm, 2);
        }
        else if (ch == GRADO_CHAPTER_CH15)
        {
            /* CH-15 escort arrival + TWO sequential irreversible choices (MED + DATA)! */
            struct Unit * envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
            EXPECT(envoy != NULL);
            envoy->xPos = 15;
            envoy->yPos = 5;
            gActiveUnit = envoy;
            GradoCh15_CheckTempleArrival();
            QueueMenus(kChooseDualConfirm, 4);
        }
        else if (ch == GRADO_CHAPTER_CH17)
        {
            GradoCh17_ReadPrayerStele();
        }
        else if (ch == GRADO_CHAPTER_CH18)
        {
            GradoCh18_FreeElwin();
            GradoCh18_ResolveRoderich(GRADO_RODERICH_CAPTURED);
            GradoCh18_ResolveLund(GRADO_LUND_CAPTURED);
            QueueMenus(kChooseDirCentral, 2);
        }
        else if (ch == GRADO_CHAPTER_CHFINAL)
        {
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID
                   && val == GRADO_DIR_CENTRAL);
        }

        /* 3. Ending scene under active START-skip! */
        menusBefore = sMenusOpenedCount;
        lockedMenusBefore = sMenusOpenedWhileNoSkip;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.startSkipArmed = 1;
        RunEventScrEx(eg->endingSceneEvents, &tr);
        EXPECT(tr.noSkipLocked == 0);
        sSkipTotalTextSkipped += tr.textSkippedCount;
        sSkipTotalBlockedSteps += tr.skipBlockedByLock;

        /* Verify clear flag ALWAYS persisted even under START-skip! */
        EXPECT(GradoState_ReadSymbol(kClearFlags[ch], (unsigned int)ch, &val) == GRADO_STATE_VALUE_VALID && val == 1);

        /* Verify MNC2 / MNC4 transition preserved under START-skip! */
        if (ch < GRADO_CHAPTER_CHFINAL)
            EXPECT(tr.mnc2Target == ch + 1);
        else
            EXPECT(tr.hitCredits == 1);

        /* Verify EVERY irreversible choice ending locked EVBIT_MODIFY(0x1) across menu + confirm! */
        if (ch == GRADO_CHAPTER_CH06 || ch == GRADO_CHAPTER_CH08
            || ch == GRADO_CHAPTER_CH10 || ch == GRADO_CHAPTER_CH11
            || ch == GRADO_CHAPTER_CH13 || ch == GRADO_CHAPTER_CH14
            || ch == GRADO_CHAPTER_CH18)
        {
            EXPECT(tr.evbitLocksEntered >= 1);
            EXPECT(tr.evbitLocksCleared >= 1);
            EXPECT(tr.skipBlockedByLock > 0);
            EXPECT(sMenusOpenedCount == menusBefore + 2);
            EXPECT(sMenusOpenedWhileNoSkip == lockedMenusBefore + 2);
            sSkipChoiceLocksVerified++;
        }
        else if (ch == GRADO_CHAPTER_CH15)
        {
            EXPECT(tr.evbitLocksEntered >= 2);
            EXPECT(tr.evbitLocksCleared >= 2);
            EXPECT(tr.skipBlockedByLock > 0);
            EXPECT(sMenusOpenedCount == menusBefore + 4);
            EXPECT(sMenusOpenedWhileNoSkip == lockedMenusBefore + 4);
            sSkipChoiceLocksVerified += 2;
        }

        sSkipChaptersVerified++;
    }

    /* All 22 chapters & all 10 irreversible choice prompts (CH02, 06, 08, 10, 11, 13, 14, 15x2, 18)! */
    sSkipMandatoryEndingGold = gPlaySt.partyGoldAmount;
    EXPECT(sSkipChaptersVerified == 22);
    EXPECT(sSkipChoiceLocksVerified == 10);
    EXPECT(sSkipMandatoryEndingGold >= 15000u);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID
           && val == GRADO_DIR_CENTRAL);
}

/* =========================================================================
 * SUITE 2: TEST-SAVE-COMPAT (Schema v1 Epoch 256, Normal & Suspend/Resume,
 *          Legacy/Out-of-Epoch/Corrupt Fail-Closed, EXILED/ABANDONED Recovery
 *          Without Resource Replay, and Missing-Direction Reopen!)
 * ========================================================================= */
static int sSaveCompatChecksPassed = 0;

static void RunSuite2_SaveCompatMatrix(void)
{
    struct GradoStateLoadDiagnostic diag;
    struct ExpansionSaveMeta badMeta;
    enum GradoStateLoadResult res;
    u8 permSnapshot[GRADO_STATE_PERMANENT_BYTES];
    u16 val = 0;
    u32 goldBefore;

    ResetCampaignStart();

    /* 2.1 Compiled epoch & schema allocation parity */
    EXPECT(gGradoCompiledSaveCompatEpoch == 256u);
    EXPECT(GRADO_SAVE_SCHEMA_VERSION == 1);
    EXPECT(GRADO_SAVE_COMPAT_EPOCH == 256);
    EXPECT(GradoState_ValidateCampaign() == GRADO_ALLOCATION_VALID);
    sSaveCompatChecksPassed++;

    /* 2.2 Normal Save + Suspend/Resume full roundtrips */
    GradoCh00_InitOpeningState();
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH14;
    gPlaySt.partyGoldAmount = 29500u;
    gPlaySt.chapterTurnNumber = 5;
    EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH02_CLEAR, CHAPTER_L_2, 1) == GRADO_STATE_VALUE_VALID);
    EXPECT(GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, GRADO_LEGITIMACY_COUNCIL) == GRADO_STATE_VALUE_VALID);
    SetFlag(2); /* chapter flag inside Suspend */
    WriteGameSave(SAVE_ID_GAME0);
    WriteSuspendSave(SAVE_ID_SUSPEND);

    /* Wipe RAM and reload Suspend save */
    memcpy(permSnapshot, gPermanentFlagBits, sizeof(permSnapshot));
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    res = GradoState_LoadNativeSave(GRADO_LOAD_SUSPEND, SAVE_ID_SUSPEND, &diag);
    EXPECT(res == GRADO_STATE_LOAD_VALID);
    EXPECT(gPlaySt.chapterIndex == GRADO_CHAPTER_CH14);
    EXPECT(gPlaySt.partyGoldAmount == 29500u);
    EXPECT(gPlaySt.chapterTurnNumber == 5);
    EXPECT(CheckFlag(2) == 1);
    EXPECT(memcmp(gPermanentFlagBits, permSnapshot, sizeof(permSnapshot)) == 0);
    sSaveCompatChecksPassed++;

    /* 2.3 Legacy lifecycle & out-of-epoch (2, 255, 257) + bad magic fail closed, preserving live RAM! */
    EXPECT(GradoState_BeginLifecycle(GRADO_LOAD_LEGACY) == GRADO_STATE_LOAD_INCOMPATIBLE);
    {
        const u16 badEpochs[3] = { 2u, 255u, 257u };
        int ei;
        for (ei = 0; ei < 3; ei++)
        {
            BuildCurrentExpansionSaveMeta(&badMeta);
            badMeta.compatEpoch = badEpochs[ei];
            badMeta.checksum = 0;
            badMeta.checksum = ExpansionSaveMetaChecksum(&badMeta);
            WriteAndVerifySramFast(&badMeta, &gSram->expansionSaveMeta, sizeof(badMeta));

            gPlaySt.partyGoldAmount = 77777u; /* sentinel live RAM value */
            res = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
            EXPECT(res == GRADO_STATE_LOAD_INCOMPATIBLE);
            EXPECT(gPlaySt.partyGoldAmount == 77777u); /* live RAM untouched! */
        }
        /* Restore valid epoch-256 metadata */
        BuildCurrentExpansionSaveMeta(&badMeta);
        WriteAndVerifySramFast(&badMeta, &gSram->expansionSaveMeta, sizeof(badMeta));
    }
    sSaveCompatChecksPassed++;

    /* 2.4 Corrupt multi-bit one-hot STATE-DIRECTION fails closed (CONFLICT) preserving live RAM! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH18;
    gPlaySt.partyGoldAmount = 38800u;
    /* Set TWO bits in STATE-DIRECTION (flags 166 and 167 simultaneously) */
    SetFlag(166);
    SetFlag(167);
    WriteGameSave(SAVE_ID_GAME1);
    ClearFlag(166);
    ClearFlag(167);
    gPlaySt.partyGoldAmount = 55555u;
    res = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME1, &diag);
    EXPECT(res == GRADO_STATE_LOAD_CONFLICT);
    EXPECT(gPlaySt.partyGoldAmount == 55555u);
    sSaveCompatChecksPassed++;

    /* 2.5 EXILED & ABANDONED & CHOICE & GUIDE_TRUTH recovery WITHOUT resource replay! */
    ResetCampaignStart();
    GradoCh00_InitOpeningState();
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH18;
    gPlaySt.partyGoldAmount = 38800u;
    /* Simulate resolved Roderich & Lund + cleared CH-02 whose one-hot values were lost, plus unset guide truth */
    EXPECT(GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, GRADO_RODERICH_CAPTURED) == GRADO_STATE_VALUE_VALID);
    EXPECT(GradoState_RecordResolution(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
    EXPECT(GradoState_WriteSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, GRADO_LUND_CAPTURED) == GRADO_STATE_VALUE_VALID);
    EXPECT(GradoState_RecordResolution(GRADO_STATE_LUND, GRADO_CHAPTER_CH18) == GRADO_STATE_VALUE_VALID);
    /* Clear their one-hot value bits while keeping resolution flags set, and clear CH-02 legitimacy value */
    ClearFlag(170); ClearFlag(171); ClearFlag(172); /* STATE-RODERICH bits */
    ClearFlag(173); ClearFlag(174); ClearFlag(175); /* STATE-LUND bits */
    EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH02_CLEAR, CHAPTER_L_2, 1) == GRADO_STATE_VALUE_VALID);
    ClearFlag(139); ClearFlag(140); ClearFlag(141); /* STATE-LEGITIMACY bits */
    ClearFlag(GRADO_INTERNAL_GUIDE_TRUTH);
    goldBefore = gPlaySt.partyGoldAmount;
    WriteGameSave(SAVE_ID_GAME0);

    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    InitUnits();
    res = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
    EXPECT(res == GRADO_STATE_LOAD_VALID);
    EXPECT(diag.guideTruthInitialized == 1);
    EXPECT(diag.recoveredCount == 3);
    EXPECT(gPlaySt.partyGoldAmount == goldBefore); /* NO resource replay! */
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID
           && val == GRADO_LEGITIMACY_COUNCIL);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID
           && val == GRADO_RODERICH_EXILED);
    EXPECT(GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, &val) == GRADO_STATE_VALUE_VALID
           && val == GRADO_LUND_ABANDONED);
    sSaveCompatChecksPassed++;

    /* 2.6 Missing-direction reopen when CH-18 is cleared without STATE-DIRECTION! */
    EXPECT(GradoState_WriteSymbol(GRADO_FLAG_CH18_CLEAR, GRADO_CHAPTER_CH18, 1) == GRADO_STATE_VALUE_VALID);
    ClearFlag(166); ClearFlag(167); ClearFlag(168); ClearFlag(169);
    WriteGameSave(SAVE_ID_GAME2);
    res = GradoState_PreflightNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME2, &diag);
    EXPECT(res == GRADO_STATE_LOAD_REOPEN);
    EXPECT(diag.recovery == GRADO_STATE_RECOVERY_REOPEN_DIRECTION);
    EXPECT(diag.missingSymbol == GRADO_STATE_DIRECTION);
    EXPECT(GradoState_ResolveEnding(GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_LOAD_REOPEN);
    sSaveCompatChecksPassed++;

    /* 2.7 Corrupt SaveBlockInfo fails closed (CORRUPT) preserving live RAM! */
    sTestSram[offsetof(struct SaveBlocks, saveBlockInfo[SAVE_ID_GAME0]) + 4] ^= 0xFFu;
    gPlaySt.partyGoldAmount = 44444u;
    res = GradoState_LoadNativeSave(GRADO_LOAD_NORMAL, SAVE_ID_GAME0, &diag);
    EXPECT(res == GRADO_STATE_LOAD_CORRUPT);
    EXPECT(gPlaySt.partyGoldAmount == 44444u);
    sSaveCompatChecksPassed++;
}

/* =========================================================================
 * SUITE 3: TEST-SOFTLOCK (Combined Worst-Case Adversarial Failure Run Across
 *          All 20 Mandatory Chapters + All 3 Difficulty Scaling Modes!)
 * ========================================================================= */
static int sAdversarialMandatoryChapters = 0;
static int sAdversarialEndingCards = 0;
static int sDifficultyMonotonicOk = 0;

static void RunSuite3_AdversarialSoftlockAndDifficulty(void)
{
    struct ExecTrace tr;
    u16 val = 0;
    int paired = 0, solo = 0;

    /* 3.1 Verify 3-difficulty enemy scaling monotonicity via real Grado_LoadUnitWithDifficulty */
    {
        static const struct UnitDefinition kProbeFoe = {
            .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
            .classIndex = CLASS_FIGHTER,
            .allegiance = FACTION_ID_RED,
            .level = 5,
            .xPosition = 5,
            .yPosition = 5,
            .items = { ITEM_AXE_IRON },
            .ai = { AI_A_00, AI_B_00, 0, 0 },
        };
        int hpEasy, hpNorm, hpHard;
        ResetCampaignStart();
        gPlaySt.chapterStateBits = 0;
        gPlaySt.config.controller = 0; /* Easy */
        EXPECT(Grado_IsEasyMode() == 1 && Grado_IsHardMode() == 0);
        hpEasy = Grado_LoadUnitWithDifficulty(&kProbeFoe)->maxHP;

        ResetCampaignStart();
        gPlaySt.chapterStateBits = 0;
        gPlaySt.config.controller = 1; /* Normal */
        EXPECT(Grado_IsEasyMode() == 0 && Grado_IsHardMode() == 0);
        hpNorm = Grado_LoadUnitWithDifficulty(&kProbeFoe)->maxHP;

        ResetCampaignStart();
        gPlaySt.chapterStateBits = PLAY_FLAG_HARD;
        gPlaySt.config.controller = 1; /* Hard */
        EXPECT(Grado_IsEasyMode() == 0 && Grado_IsHardMode() == 1);
        hpHard = Grado_LoadUnitWithDifficulty(&kProbeFoe)->maxHP;

        EXPECT(hpEasy <= hpNorm && hpNorm <= hpHard);
        sDifficultyMonotonicOk = 1;
    }

    /* 3.2 Combined worst-case adversarial failure playthrough:
     *   - Skip ALL optional recruits (Reva, Odo, Perrin, Rein, Vera, Falk, Halric, Elna, Artur)
     *   - Retire ALL 4 core axes immediately upon arrival (Duessel, Natasha, Knoll, Cormag)
     *   - Permadeath returning allies (Franz, Vanessa, Neimi, Colm, Gerik, Marisa, Tethys, Saleh, Ewan, Tana, L'Arachel, Dozla)
     *   - Open ZERO chests, visit ZERO optional villages, skip CH-05X & CH-18X
     *   - Pick worst-case shop-closing / isolation choices (RENAIS=DECLINE, SALTROAD=SUPPRESS, MED=REFUSE)
     *   - Lose CH-00 cortege & all 4 CH-04 civilians
     *   -> MUST STILL clear every mandatory chapter through CH-FINAL -> MNC4 -> CharacterEndings with Amelia solo! */
    ResetCampaignStart();
    gPlaySt.chapterStateBits = PLAY_FLAG_HARD;

    /* CH-00: lose cortege, retire Duessel & Natasha immediately! */
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    GradoCh00_InitOpeningState();
    ClearUnit(GetUnitFromCharId(GRADO_CHAR_CORTEGE));
    GradoCh00_CheckCortegeStatus();
    SimulateCoreRetreat(GRADO_CHAR_DUESSEL);
    SimulateCoreRetreat(GRADO_CHAR_NATASHA);
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(CHAPTER_L_PROLOGUE)->endingSceneEvents, &tr);
    EXPECT(tr.mnc2Target == CHAPTER_L_1);
    sAdversarialMandatoryChapters++;

    /* CH-01: skip both villages (no Reva!) */
    gPlaySt.chapterIndex = CHAPTER_L_1;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh01_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) == NULL);
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(CHAPTER_L_1)->endingSceneEvents, &tr);
    EXPECT(tr.mnc2Target == CHAPTER_L_2);
    sAdversarialMandatoryChapters++;

    /* CH-02: skip Odo/Perrin, LOCAL legitimacy (shop closed!), retire Knoll on join */
    gPlaySt.chapterIndex = CHAPTER_L_2;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh02_InitOpeningState();
    GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_LOCAL);
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(CHAPTER_L_2)->endingSceneEvents, &tr);
    EXPECT(tr.mnc2Target == CHAPTER_L_3);
    SimulateCoreRetreat(GRADO_CHAR_KNOLL);
    sAdversarialMandatoryChapters++;

    /* CH-03: retire Cormag immediately! */
    gPlaySt.chapterIndex = CHAPTER_L_3;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh03_InitOpeningState();
    SimulateCoreRetreat(GRADO_CHAR_CORMAG);
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(CHAPTER_L_3)->endingSceneEvents, &tr);
    EXPECT(tr.mnc2Target == CHAPTER_L_4);
    sAdversarialMandatoryChapters++;

    /* CH-04: skip Rein, lose all civilians, open zero chests */
    gPlaySt.chapterIndex = CHAPTER_L_4;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh04_InitOpeningState();
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(CHAPTER_L_4)->endingSceneEvents, &tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH05);
    sAdversarialMandatoryChapters++;

    /* CH-05: skip Vera & Lyon's Box -> skips optional CH-05X straight to CH-06! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH05;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh05_InitOpeningState();
    EXPECT(GradoCh05_IsCh05xUnlocked() == 0);
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH05)->endingSceneEvents, &tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH06);
    sAdversarialMandatoryChapters++;

    /* CH-06: permadeath all 4 Renais allies, RENAIS=DECLINE! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH06;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh06_InitOpeningState();
    SimulateOrdinaryPermadeath(GRADO_CHAR_FRANZ, GRADO_CHAPTER_CH06);
    SimulateOrdinaryPermadeath(GRADO_CHAR_VANESSA, GRADO_CHAPTER_CH06);
    SimulateOrdinaryPermadeath(GRADO_CHAR_NEIMI, GRADO_CHAPTER_CH06);
    SimulateOrdinaryPermadeath(GRADO_CHAR_COLM, GRADO_CHAPTER_CH06);
    {
        const int declineMenu[2] = { 2, 0 };
        QueueMenus(declineMenu, 2);
        memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
        RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH06)->endingSceneEvents, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH07);
    }
    sAdversarialMandatoryChapters++;

    /* CH-07: Cormag retired -> Falk cannot be recruited, still clears to CH-08! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH07;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh07_InitOpeningState();
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(GradoCh07_TryRecruitFalk() == 0);
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH07)->endingSceneEvents, &tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH08);
    sAdversarialMandatoryChapters++;

    /* CH-08: skip Halric, permadeath Gerik/Marisa/Tethys, SALTROAD=SUPPRESS! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH08;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh08_InitOpeningState();
    SimulateOrdinaryPermadeath(GRADO_CHAR_GERIK, GRADO_CHAPTER_CH08);
    SimulateOrdinaryPermadeath(GRADO_CHAR_MARISA, GRADO_CHAPTER_CH08);
    SimulateOrdinaryPermadeath(GRADO_CHAR_TETHYS, GRADO_CHAPTER_CH08);
    {
        const int suppressMenu[2] = { 0, 0 };
        QueueMenus(suppressMenu, 2);
        memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
        RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH08)->endingSceneEvents, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH09);
    }
    sAdversarialMandatoryChapters++;

    /* CH-09..CH-14: skip Elna/Artur, permadeath Saleh/Ewan/Tana, close shops */
    {
        const int m9to14[6] = {
            GRADO_CHAPTER_CH09, GRADO_CHAPTER_CH10, GRADO_CHAPTER_CH11,
            GRADO_CHAPTER_CH12, GRADO_CHAPTER_CH13, GRADO_CHAPTER_CH14,
        };
        int k;
        for (k = 0; k < 6; k++)
        {
            u8 ch = (u8)m9to14[k];
            const int opt2[2] = { 2, 0 };
            gPlaySt.chapterIndex = ch;
            ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
            memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
            RunEventScrEx(GetChapterEventDataPointer(ch)->beginningSceneEvents, &tr);
            if (ch == GRADO_CHAPTER_CH11)
            {
                struct Unit * wagon = GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON);
                EXPECT(wagon != NULL);
                wagon->xPos = 18;
                wagon->yPos = 6;
                gActiveUnit = wagon;
                GradoCh11_CheckGrainDelivered();
            }
            else if (ch == GRADO_CHAPTER_CH12)
            {
                SimulateOrdinaryPermadeath(GRADO_CHAR_SALEH, ch);
                SimulateOrdinaryPermadeath(GRADO_CHAR_EWAN, ch);
            }
            else if (ch == GRADO_CHAPTER_CH13)
            {
                SimulateOrdinaryPermadeath(GRADO_CHAR_TANA, ch);
            }
            if (ch == GRADO_CHAPTER_CH10 || ch == GRADO_CHAPTER_CH11
                || ch == GRADO_CHAPTER_CH13 || ch == GRADO_CHAPTER_CH14)
            {
                QueueMenus(opt2, 2);
            }
            memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
            RunEventScrEx(GetChapterEventDataPointer(ch)->endingSceneEvents, &tr);
            EXPECT(tr.mnc2Target == ch + 1);
            sAdversarialMandatoryChapters++;
        }
    }

    /* CH-15: Natasha & Knoll both retired (ABSENT flags set!), permadeath L'Arachel/Dozla, MED=REFUSE (shop closed!) */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH15;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh15_InitOpeningState();
    SimulateOrdinaryPermadeath(GRADO_CHAR_LARACHEL, GRADO_CHAPTER_CH15);
    SimulateOrdinaryPermadeath(GRADO_CHAR_DOZLA, GRADO_CHAPTER_CH15);
    {
        struct Unit * envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        const int refuseDual[4] = { 2, 0, 2, 0 }; /* MED=REFUSE, DATA=RETAIN */
        EXPECT(envoy != NULL);
        envoy->xPos = 15;
        envoy->yPos = 5;
        gActiveUnit = envoy;
        GradoCh15_CheckTempleArrival();
        QueueMenus(refuseDual, 4);
        memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
        RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH15)->endingSceneEvents, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH16);
        /* With Natasha & Knoll retired, production contract records ABSENT flags & substitutes LIMITED / JOINT! */
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_MED_NATASHA_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_DATA_KNOLL_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_MED_LIMITED);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_DATA_JOINT);
    }
    sAdversarialMandatoryChapters++;

    /* CH-16, CH-17, CH-18 (skip CH-18X!), CH-FINAL -> MNC4 -> CharacterEndings! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH16;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh16_InitOpeningState();
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH16)->endingSceneEvents, &tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH17);
    sAdversarialMandatoryChapters++;

    gPlaySt.chapterIndex = GRADO_CHAPTER_CH17;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh17_InitOpeningState();
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH17)->endingSceneEvents, &tr);
    EXPECT(tr.mnc2Target == GRADO_CHAPTER_CH18);
    sAdversarialMandatoryChapters++;

    gPlaySt.chapterIndex = GRADO_CHAPTER_CH18;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh18_InitOpeningState();
    GradoCh18_ResolveRoderich(GRADO_RODERICH_KILLED);
    GradoCh18_ResolveLund(GRADO_LUND_ESCAPED);
    {
        const int dirReckoning[2] = { 3, 0 }; /* RECKONING + Yes */
        QueueMenus(dirReckoning, 2);
        memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
        RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH18)->endingSceneEvents, &tr);
        EXPECT(tr.mnc2Target == GRADO_CHAPTER_CHFINAL); /* Skipped optional CH-18X! */
    }
    sAdversarialMandatoryChapters++;

    gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoChFinal_InitOpeningState();
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CHFINAL)->endingSceneEvents, &tr);
    EXPECT(tr.hitCredits == 1);
    EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
    sAdversarialMandatoryChapters++;

    /* Confirm CharacterEndings runs cleanly with ZERO paired cards and valid solo/permadeath cards! */
    sAdversarialEndingCards = RunCharacterEndingsCount(&paired, &solo);
    EXPECT(paired == 0);
    EXPECT(solo >= 1);
    EXPECT(sAdversarialMandatoryChapters == 20);

    /* 3.3 Explicit closed-shop check: active Natasha selecting MED=REFUSE closes CH-15 shop without softlock! */
    ResetCampaignStart();
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH15;
    GradoCh15_InitOpeningState();
    EXPECT(GradoCh15_IsShopOpen() == 1);
    GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_REFUSE);
    EXPECT(GradoCh15_IsShopOpen() == 0);
}

/* =========================================================================
 * SUITE 4: TEST-AI (FEAT-AI-SWITCH Transitions Across Production Chapters)
 * ========================================================================= */
static int sAiTransitionsVerified = 0;

static void RunSuite4_AiSwitchRegressions(void)
{
    struct Unit * u;

    /* 4.1 CH-00 boss aggro switch (AI_B_03 -> AI_B_00) */
    ResetCampaignStart();
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    GradoCh00_InitOpeningState();
    u = GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER);
    EXPECT(u != NULL && u->ai2 == AI_B_03);
    GradoCh00_SwitchBossToAggro();
    EXPECT(u->ai1 == AI_A_00 && u->ai2 == AI_B_00);
    sAiTransitionsVerified++;

    /* 4.2 CH-01 Garr damage-triggered boss aggro switch (AI_B_03 -> AI_B_00) */
    ResetCampaignStart();
    gPlaySt.chapterIndex = CHAPTER_L_1;
    GradoCh01_InitOpeningState();
    u = GetUnitFromCharId(GRADO_CHAR_BOSS_CH01_GARR);
    EXPECT(u != NULL && u->ai2 == AI_B_03);
    u->curHP = (s8)(u->maxHP - 5);
    GradoCh01_CheckBossDamagedAggro();
    EXPECT(u->ai1 == AI_A_00 && u->ai2 == AI_B_00);
    sAiTransitionsVerified++;

    /* 4.3 CH-02 legitimacy AI & faction switches: LOCAL -> aggro (AI_A_00/AI_B_00), CENTRAL -> FACTION_GREEN */
    ResetCampaignStart();
    gPlaySt.chapterIndex = CHAPTER_L_2;
    GradoCh02_InitOpeningState();
    u = GetUnitFromCharId(GRADO_CHAR_CH02_WAVERING_GARRISON);
    EXPECT(u != NULL && u->ai2 == AI_B_03);
    GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_LOCAL);
    EXPECT(u->ai1 == AI_A_00 && u->ai2 == AI_B_00);
    ResetCampaignStart();
    gPlaySt.chapterIndex = CHAPTER_L_2;
    GradoCh02_InitOpeningState();
    GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_CENTRAL);
    EXPECT(GetUnitFromCharIdAndFaction(GRADO_CHAR_CH02_WAVERING_GARRISON, FACTION_GREEN) != NULL);
    sAiTransitionsVerified++;

    /* 4.4 CH-03 Kahn persuasion faction-switch removes wavering wyverns from red */
    ResetCampaignStart();
    gPlaySt.chapterIndex = CHAPTER_L_3;
    GradoCh03_InitOpeningState();
    EXPECT(GradoCh03_ApplyFactionSwitch() >= 1);
    sAiTransitionsVerified++;

    /* 4.5 CH-04 Hagen aggro switch (AI_B_03 -> AI_B_00) + green civilian autonomous escape AI */
    ResetCampaignStart();
    gPlaySt.chapterIndex = CHAPTER_L_4;
    GradoCh04_InitOpeningState();
    u = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);
    EXPECT(u != NULL && u->ai2 == AI_B_03);
    GradoCh04_SwitchBossToAggro();
    EXPECT(u->ai1 == AI_A_00 && u->ai2 == AI_B_00);
    u = GetUnitFromCharId(GRADO_CHAR_CH04_CIV_01);
    EXPECT(u != NULL && u->ai1 == AI_A_06 && u->ai2 == AI_B_0C);
    EXPECT(GradoCh04_RecordAutonomousCivilianEscape(GRADO_CHAR_CH04_CIV_01) == 1);
    sAiTransitionsVerified++;

    /* 4.6 CH-17 five phantom generals + Roderich withdrawal AI state */
    ResetCampaignStart();
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH17;
    GradoCh17_InitOpeningState();
    u = GetUnitFromCharId(GRADO_CHAR_PHANTOM_VALTER);
    EXPECT(u != NULL && u->ai1 == AI_A_00 && u->ai2 == AI_B_00);
    u = GetUnitFromCharId(GRADO_CHAR_PHANTOM_GLEN);
    EXPECT(u != NULL && u->ai1 == AI_A_03 && u->ai2 == AI_B_03);
    GradoCh17_MarkRoderichWithdraw();
    GradoCh17_WithdrawRoderich();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_RODERICH) == NULL);
    sAiTransitionsVerified++;
}

/* =========================================================================
 * SUITE 5: TEST-MAPCHANGE (Exhaustive Walk of Every MapChange in CH-00..CH-FINAL
 *          via Real GetChapterMapChangesPointer + GetMapChangeIdAt!)
 * ========================================================================= */
static int sMapChangeChaptersChecked = 0;
static int sMapChangeEntriesVerified = 0;
static int sMapChangeNegControls = 0;

static void RunSuite5_ExhaustiveMapChanges(void)
{
    int ch;
    for (ch = 0; ch < 22; ch++)
    {
        const struct MapChange * mc;
        int expectedId = 0;
        gPlaySt.chapterIndex = (u8)ch;
        mc = (const struct MapChange *)GetChapterMapChangesPointer((unsigned)ch);
        EXPECT(mc != NULL);

        while (mc->id >= 0)
        {
            int resolved;
            EXPECT(mc->id == expectedId);
            EXPECT(mc->data != NULL);
            EXPECT(mc->xSize >= 1 && mc->ySize >= 1);
            EXPECT(mc->xOrigin < 24 && mc->yOrigin < 24);
            resolved = GetMapChangeIdAt(mc->xOrigin, mc->yOrigin);
            EXPECT(resolved == mc->id);
            CallTileChangeEvent((u16)mc->id);
            expectedId++;
            sMapChangeEntriesVerified++;
            mc++;
        }

        /* Negative control: corner tile (0,0) has no map change in any Grado chapter */
        EXPECT(GetMapChangeIdAt(0, 0) == -1);
        sMapChangeNegControls++;
        sMapChangeChaptersChecked++;
    }
    EXPECT(sMapChangeChaptersChecked == 22);
    EXPECT(sMapChangeEntriesVerified >= 30);
    EXPECT(sMapChangeNegControls == 22);
}

int main(void)
{
    RunSuite1_SkipSafeAll22Chapters();
    RunSuite2_SaveCompatMatrix();
    RunSuite3_AdversarialSoftlockAndDifficulty();
    RunSuite4_AiSwitchRegressions();
    RunSuite5_ExhaustiveMapChanges();

    printf("{\n");
    printf("  \"status\": \"ok\",\n");
    printf("  \"milestone\": \"M11\",\n");
    printf("  \"issue\": \"#339\",\n");
    printf("  \"tests\": [\"TEST-REGRESSION-SUITE\", \"TEST-SKIP-SAFE\", \"TEST-SAVE-COMPAT\", \"TEST-SOFTLOCK\", \"TEST-AI\", \"TEST-MAPCHANGE\"],\n");
    printf("  \"skip_safe\": {\n");
    printf("    \"chapters_verified\": %d,\n", sSkipChaptersVerified);
    printf("    \"irreversible_choice_locks_verified\": %d,\n", sSkipChoiceLocksVerified);
    printf("    \"text_boxes_skipped_safely\": %d,\n", sSkipTotalTextSkipped);
    printf("    \"start_skip_attempts_blocked_during_choices\": %d,\n", sSkipTotalBlockedSteps);
    printf("    \"mandatory_ending_gold_preserved\": %u\n", (unsigned)sSkipMandatoryEndingGold);
    printf("  },\n");
    printf("  \"save_compat\": {\n");
    printf("    \"compiled_epoch\": %u,\n", (unsigned)gGradoCompiledSaveCompatEpoch);
    printf("    \"schema_version\": %d,\n", GRADO_SAVE_SCHEMA_VERSION);
    printf("    \"checks_passed\": %d,\n", sSaveCompatChecksPassed);
    printf("    \"normal_and_suspend_roundtrip\": true,\n");
    printf("    \"legacy_and_out_of_epoch_rejected\": true,\n");
    printf("    \"corrupt_multibit_and_blockinfo_fail_closed\": true,\n");
    printf("    \"exiled_and_abandoned_recovery_no_replay\": true,\n");
    printf("    \"missing_direction_reopen_verified\": true\n");
    printf("  },\n");
    printf("  \"softlock_and_difficulty\": {\n");
    printf("    \"adversarial_mandatory_chapters_cleared\": %d,\n", sAdversarialMandatoryChapters);
    printf("    \"adversarial_ending_cards_rendered\": %d,\n", sAdversarialEndingCards);
    printf("    \"three_difficulty_monotonic\": %s\n", sDifficultyMonotonicOk ? "true" : "false");
    printf("  },\n");
    printf("  \"ai_switch\": {\n");
    printf("    \"transitions_verified\": %d\n", sAiTransitionsVerified);
    printf("  },\n");
    printf("  \"map_changes\": {\n");
    printf("    \"chapters_checked\": %d,\n", sMapChangeChaptersChecked);
    printf("    \"entries_verified\": %d,\n", sMapChangeEntriesVerified);
    printf("    \"negative_controls_passed\": %d\n", sMapChangeNegControls);
    printf("  }\n");
    printf("}\n");
    return 0;
}
