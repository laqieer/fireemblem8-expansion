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

/* Real production handlers linked directly from src/event.c, src/eventscr.c, src/eventscr_utils.c,
 * src/bmtrick.c, src/eventinfo.c (via native_flags.c), src/hardware.c, src/proc.c, src/uimenu.c */
extern u8 Event02_EvBitAndIdMod(struct EventEngineProc * proc);
extern u8 Event03_CheckEvBitOrId(struct EventEngineProc * proc);
extern u8 Event0D_AsmCall(struct EventEngineProc * proc);
extern u8 Event10_ModifyEvBit(struct EventEngineProc * proc);
extern u8 Event27_MapChange(struct EventEngineProc * proc);
extern void TriggerMapChanges(u16 id, s8 flag, ProcPtr parent);
extern bool IsMapChangeInBounds(const struct MapChange * mapChange);
extern CONST_DATA EventListScr EventScr_TriggerQueuedTileChanges[];
extern bool8 EventEngine_CanStartSkip(struct EventEngineProc * proc);
extern void EventEngine_StartSkip(struct EventEngineProc * proc);
extern void _UpdateKeyStatus(struct KeyStatusBuffer * keyStatus, s16 keys);
extern void ResetKeyStatus(struct KeyStatusBuffer * keyStatus);

/* Global engine RAM surfaces (gPaletteBuffer, gBG0..3TilemapBuffer, gKeyStatusPtr come from real src/hardware.c) */
struct PlaySt gPlaySt;
struct Unit gUnitArrayBlue[62];
struct Unit gUnitArrayRed[50];
struct Unit gUnitArrayGreen[20];
struct Unit gUnitArrayPurple[5];
struct Unit * gActiveUnit = NULL;
u32 gEventSlots[EVENT_SLOT_COUNT];
u32 gEventSlotQueue[EVENT_SLOT_QUEUE_COUNT];
u32 gEventSlotCounter = 0u;
struct EnqueuedEventCall gEventCallQueue[16];
struct ProcCmd gGenericProc[4];
u8 gPermanentFlagBits[0x20];
u8 gChapterFlagBits[0x10];
struct ActionData gActionData;
struct BmSt gBmSt;
struct BattleUnit gBattleActor;
struct BattleUnit gBattleTarget;
CONST_DATA struct Unit * gUnitLookup[0x100] = { 0 };
struct LCDControlBuffer gLCDControlBuffer;
u8 gGenericBuffer[0x2000];
struct GMapData gGMData;
struct Struct030017A0 gDungeonState;
struct ExtraMapInfo * gExtraMapInfo = NULL;
const void * gChapterDataAssetTable[0x100] = { 0 };
struct Font * gActiveFont = NULL;
struct Font gDefaultFont;
ChapTitle chap_title_data[0x50];
s8 sModifiedPalette;
u8 sModifiedBGs;
u16 gKeyStatusIgnoredSt;
struct ActiveEventRegistry gActiveEventRegistry;
u16 gUnknown_0202BCB0[0x100];

/* Minimal proc script anchors required by real src/uimenu.c and src/event.c */
CONST_DATA struct ProcCmd ProcScr_CamMove[] = { PROC_END };
CONST_DATA struct ProcCmd ProcScr_MuDeathFade[] = { PROC_END };
CONST_DATA struct ProcCmd gProcScr_TalkOpen[] = { PROC_END };
static CONST_DATA struct ProcCmd sHostEvProcScr[] = { PROC_BLOCK, PROC_END };
static CONST_DATA struct ProcCmd sHostEndingProbeScript[] = { PROC_LABEL(100), PROC_END };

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
static char sHostMsgBuf[2048];
static int sAutoExecCalledEvent = 0;
static int sGameOverEventCalled = 0;
static const EventScr * sPendingTileChangeEvent = NULL;
static const struct MapChange * sOverrideMapChanges = NULL;

/* Real production MenuProc / EventEngineProc telemetry */
static struct EventEngineProc * sActiveEvProc = NULL;
static struct MenuProc * sLastOpenedMenuProc = NULL;
static int sMenuQueue[64];
static int sMenuQueueLen = 0;
static int sMenuQueuePos = 0;
static int sMenusOpenedCount = 0;
static int sMenusOpenedWhileNoSkip = 0;
static int sMenuHeldARejectedCount = 0;
static int sMenuStartBlockedCount = 0;
static int sMenuFreshAConfirmedCount = 0;
static int sMenuBBlockedCount = 0;
static int sMenuBCancelledCount = 0;

/* Production victory-trigger trace (Suite 3 adversarial clears) */
static int sTriggeredEndMnc2 = -1;
static int sTriggeredEndCredits = 0;
static int sTriggeredCallEvents = 0;
static int sTriggeredEndingCalls = 0;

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
void InitTargets(int x, int y) { (void)x; (void)y; }
void AddTarget(int x, int y, int u, int t) { (void)x; (void)y; (void)u; (void)t; }

/* Minimal graphics/UI stubs required to link unmodified src/uimenu.c and src/event.c */
int __wrap_BattleEventEngineExists(void) { return 0; }
void LockGame(void) {}
void UnlockGame(void) {}
void StartGreenText(ProcPtr parent) { (void)parent; }
void EndGreenText(void) {}
void DrawUiFrame(u16 * tm, int x, int y, int w, int h, int tileref, int style)
{
    (void)tm; (void)x; (void)y; (void)w; (void)h; (void)tileref; (void)style;
}
void ClearUiFrame(u16 * tm, int x, int y, int w, int h)
{
    (void)tm; (void)x; (void)y; (void)w; (void)h;
}
void DrawUiItemHoverExt(int bg, int base, int x, int y, int w)
{
    (void)bg; (void)base; (void)x; (void)y; (void)w;
}
void ClearUiItemHoverExt(int bg, int base, int x, int y, int w)
{
    (void)bg; (void)base; (void)x; (void)y; (void)w;
}
void DisplayUiHand(int x, int y) { (void)x; (void)y; }
void DisplayFrozenUiHand(int x, int y) { (void)x; (void)y; }
void EndFaceById(int id) { (void)id; }
void StartHelpBox(int x, int y, int msg) { (void)x; (void)y; (void)msg; }
void CloseHelpBox(void) {}
void LoadHelpBoxGfx(void * dest, int pal) { (void)dest; (void)pal; }
int GetUiHandPrevDisplayX(void) { return 0; }
int GetUiHandPrevDisplayY(void) { return 0; }
bool8 IsBattleDeamonActive(void) { return FALSE; }
bool GetZero(void) { return FALSE; }
s8 WM_Exists(void) { return FALSE; }
void StartLockingFadeToBlack(int speed, ProcPtr parent) { (void)speed; (void)parent; }
void GMapScreen_OnWorldmapEventUpdate(void) {}
void ForceScreenToBlack(void) {}

/* Wrap real src/uimenu.c::StartMenu solely to record EV_STATE_NOSKIP & menu handle;
 * all menu creation, newKeys=0 clearing, and input handling execute in real src/uimenu.c! */
struct MenuProc * __real_StartMenu(const struct MenuDef * d, ProcPtr p);
struct MenuProc * __wrap_StartMenu(const struct MenuDef * d, ProcPtr p)
{
    struct MenuProc * mp;
    sMenusOpenedCount++;
    if (sActiveEvProc != NULL && (sActiveEvProc->evStateBits & EV_STATE_NOSKIP) != 0)
        sMenusOpenedWhileNoSkip++;
    mp = __real_StartMenu(d, p);
    sLastOpenedMenuProc = mp;
    return mp;
}

void StartArmoryScreen(struct Unit * u, u16 * l, ProcPtr p) { (void)u; (void)l; (void)p; }
void StartArmoryScreenOrphaned(struct Unit * u, u16 * l) { (void)u; (void)l; }
void StartVendorScreenOrphaned(struct Unit * u, u16 * l) { (void)u; (void)l; }
void StartSecretShopScreenOrphaned(struct Unit * u, u16 * l) { (void)u; (void)l; }
void SetEventId_08083D80(int eid) { SetFlag(eid); }
void StartBattleTalk(u16 m) { (void)m; }
void __wrap_CallBattleQuoteEventInBattle(u16 m) { (void)m; }
void __wrap_EventEngine_CreateBattle(const u16 * ev) { (void)ev; }
void __wrap_CallMapSupportEvent(u16 m, u16 t) { (void)m; (void)t; }
void __wrap_CallChestOpeningEvent(u16 id, u16 item) { (void)id; (void)item; }
void __wrap_CallGameOverEvent(void) { sGameOverEventCalled++; SetFlag(EVFLAG_GAMEOVER); }
void ExpansionBgm_Start(int ctx, int song, int spd, struct MusicPlayerInfo * p)
{
    (void)ctx; (void)song; (void)spd; (void)p;
}
void m4aSongNumStart(u16 id) { (void)id; }
void PlaySoundEffect(int id) { (void)id; }
bool IsUnitMagicSealed(struct Unit * u) { (void)u; return FALSE; }
void SetCursorMapPosition(int x, int y) { gBmSt.playerCursor.x = (s16)x; gBmSt.playerCursor.y = (s16)y; }
int Div(int a, int b) { return b != 0 ? (a / b) : 0; }
void CpuSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void CpuFastSet(const void * s, void * d, u32 m) { (void)s; (void)d; (void)m; }
void Decompress(void const * s, void * d) { (void)s; (void)d; }
void RefreshAllies(void) {}
void RefreshTerrainBmMap(void) {}
void RenderBmMapOnBg2(void) {}
void RenderBmMap(void) {}
void RefreshEntityBmMaps(void) {}
void RefreshUnitSprites(void) {}
void MakeNew6CBMXFADE2(s8 a, ProcPtr p) { (void)a; (void)p; }
void RevertMapChange(int id) { (void)id; }
int NextRN_100(void) { return 50; }
CONST_DATA EventScr EventScr_GameOver[] = { ENDA };
CONST_DATA EventListScr EventScr_CommonPrep[] = { ENDA };
CONST_DATA EventListScr EventScr_SkirmishCommonEnd[] = { ENDA };

/* Forward GetChapterMapChangesPointer straight to production chapterdata.c unless
 * Suite 5's negative-control harness explicitly installs an adversarial MapChange table. */
const void * __real_GetChapterMapChangesPointer(unsigned chIndex);
const void * __wrap_GetChapterMapChangesPointer(unsigned chIndex)
{
    if (sOverrideMapChanges != NULL)
        return sOverrideMapChanges;
    return __real_GetChapterMapChangesPointer(chIndex);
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
 * Production-Backed EventScr Driver (Real src/event.c EventEngine_CanStartSkip
 * & EventEngine_StartSkip, Real src/eventscr.c Event10_ModifyEvBit /
 * Event02_EvBitAndIdMod / Event03_CheckEvBitOrId, Real src/hardware.c
 * _UpdateKeyStatus, Real src/proc.c Proc Scheduler, Real src/uimenu.c Menu!)
 * ========================================================================= */
struct ExecTrace
{
    int textShownCount;
    int textSkippedCount;
    int asmc2SkippedCount;
    int evbitLocksEntered;
    int evbitLocksCleared;
    int skipBlockedByLock;
    int mnc2Target;
    int hitCredits;
    int gameOverHit;
    int itemsGiven;
    int startSkipArmed;
    int noSkipLocked;
};

static void RunEventScrWithProc(const EventScr * scr, struct ExecTrace * tr, struct EventEngineProc * evProc);
static void RunEventScrEx(const EventScr * scr, struct ExecTrace * tr);

static void FlushPendingTileChangeEvent(void)
{
    if (sPendingTileChangeEvent != NULL)
    {
        const EventScr * ev = sPendingTileChangeEvent;
        struct ExecTrace tcTr;
        sPendingTileChangeEvent = NULL;
        memset(&tcTr, 0, sizeof(tcTr));
        tcTr.mnc2Target = -1;
        RunEventScrEx(ev, &tcTr);
    }
}

void __wrap_CallEvent(const u16 * ev, u8 t)
{
    (void)t;
    sTriggeredCallEvents++;
    /* Real src/event.c::CallTileChangeEvent calls CallEvent(EventScr_TriggerQueuedTileChanges)
     * BEFORE writing gEventSlots[0xD] = 1 and gEventSlotQueue[0] = tileChangeIndex (on GBA
     * the started EventEngineProc runs on the next frame). Defer only that script until
     * CallTileChangeEvent finishes populating the queue! */
    if ((const EventListScr *)ev == EventScr_TriggerQueuedTileChanges)
    {
        sPendingTileChangeEvent = (const EventScr *)ev;
        return;
    }
    if (sAutoExecCalledEvent && ev != NULL)
    {
        const struct ChapterEventGroup * eg = GetChapterEventDataPointer(gPlaySt.chapterIndex);
        struct ExecTrace subTr;
        if (eg != NULL && (const EventScr *)ev == eg->endingSceneEvents)
            sTriggeredEndingCalls++;
        memset(&subTr, 0, sizeof(subTr));
        subTr.mnc2Target = -1;
        RunEventScrEx((const EventScr *)ev, &subTr);
        if (subTr.mnc2Target >= 0)
            sTriggeredEndMnc2 = subTr.mnc2Target;
        if (subTr.hitCredits)
            sTriggeredEndCredits = 1;
    }
}

/* Drive an active real src/uimenu.c MenuProc through real _UpdateKeyStatus + Proc_Run:
 *  1) Prove HELD A_BUTTON (carried over from prior dialogue/menu) does NOT prematurely confirm!
 *  2) Prove fresh START_BUTTON while EV_STATE_NOSKIP is set does NOT skip or close the menu!
 *  3) Execute queued menu action (-2: prove B blocked on choice menu & continue; -1: B-cancel
 *     confirm menu; >=0: real DPAD_DOWN taps + release + fresh A_BUTTON confirmation!). */
static void DriveActiveMenuWithRealKeys(struct EventEngineProc * evProc, struct ExecTrace * tr)
{
    struct MenuProc * mp = sLastOpenedMenuProc;
    int frame;

    EXPECT(mp != NULL);
    EXPECT(evProc->proc_lockCnt > 0);

    /* Step 1: Frame 0 after StartMenuCore (which cleared newKeys=0) — advance past PROC_SLEEP(0)
     * into Menu_OnInit/Menu_OnIdle while player is STILL HOLDING A_BUTTON continuously! */
    for (frame = 0; frame < 5; frame++)
    {
        _UpdateKeyStatus(gKeyStatusPtr, A_BUTTON);
        EXPECT((gKeyStatusPtr->heldKeys & A_BUTTON) != 0);
        EXPECT((gKeyStatusPtr->newKeys & A_BUTTON) == 0);
        Proc_Run(gProcTreeRootArray[3]);
        /* Menu MUST remain open — held A must NEVER confirm an irreversible choice! */
        EXPECT(evProc->proc_lockCnt > 0);
    }
    sMenuHeldARejectedCount++;

    /* Step 2: Release A, then press fresh START_BUTTON during the open choice menu! */
    _UpdateKeyStatus(gKeyStatusPtr, 0);
    Proc_Run(gProcTreeRootArray[3]);
    _UpdateKeyStatus(gKeyStatusPtr, START_BUTTON);
    EXPECT((gKeyStatusPtr->newKeys & START_BUTTON) != 0);
    if ((evProc->evStateBits & EV_STATE_NOSKIP) != 0)
    {
        /* Mirror exact src/event.c::EventEngine_OnUpdate skip guard! */
        EXPECT(EventEngine_CanStartSkip(evProc) == FALSE);
        EXPECT((evProc->evStateBits & EV_STATE_SKIPPING) == 0);
        tr->skipBlockedByLock++;
    }
    Proc_Run(gProcTreeRootArray[3]);
    EXPECT(evProc->proc_lockCnt > 0);
    sMenuStartBlockedCount++;

    /* Step 3: Drive queued player input via real ProcessMenuDpadInput & ProcessMenuSelectInput! */
    while (evProc->proc_lockCnt > 0)
    {
        int act, taps;
        EXPECT(sMenuQueuePos < sMenuQueueLen);
        act = sMenuQueue[sMenuQueuePos++];

        if (act == -2)
        {
            /* Negative control: fresh B press on irreversible primary choice MUST be blocked! */
            _UpdateKeyStatus(gKeyStatusPtr, 0);
            Proc_Run(gProcTreeRootArray[3]);
            _UpdateKeyStatus(gKeyStatusPtr, B_BUTTON);
            EXPECT((gKeyStatusPtr->newKeys & B_BUTTON) != 0);
            Proc_Run(gProcTreeRootArray[3]);
            EXPECT(evProc->proc_lockCnt > 0);
            sMenuBBlockedCount++;
            continue;
        }

        if (act < 0)
        {
            /* Fresh B press on confirmation Yes/No cancels cleanly without committing! */
            _UpdateKeyStatus(gKeyStatusPtr, 0);
            Proc_Run(gProcTreeRootArray[3]);
            _UpdateKeyStatus(gKeyStatusPtr, B_BUTTON);
            EXPECT((gKeyStatusPtr->newKeys & B_BUTTON) != 0);
            Proc_Run(gProcTreeRootArray[3]);
            EXPECT(evProc->proc_lockCnt == 0);
            sMenuBCancelledCount++;
            break;
        }

        /* Navigate with real DPAD_DOWN taps to target item index */
        _UpdateKeyStatus(gKeyStatusPtr, 0);
        Proc_Run(gProcTreeRootArray[3]);
        for (taps = 0; taps < act; taps++)
        {
            _UpdateKeyStatus(gKeyStatusPtr, DPAD_DOWN);
            EXPECT((gKeyStatusPtr->newKeys & DPAD_DOWN) != 0);
            Proc_Run(gProcTreeRootArray[3]);
            _UpdateKeyStatus(gKeyStatusPtr, 0);
            Proc_Run(gProcTreeRootArray[3]);
        }
        EXPECT((int)mp->itemCurrent == act);

        /* Fresh A_BUTTON press confirms the selected item in real ProcessMenuSelectInput! */
        _UpdateKeyStatus(gKeyStatusPtr, A_BUTTON);
        EXPECT((gKeyStatusPtr->newKeys & A_BUTTON) != 0);
        Proc_Run(gProcTreeRootArray[3]);
        EXPECT(evProc->proc_lockCnt == 0);
        sMenuFreshAConfirmedCount++;
        /* Leave A_BUTTON held in gKeyStatusPtr so if the VERY NEXT ASMC opens a confirmation
         * menu, it naturally tests held-A carry-over across choice -> confirm! */
    }
    sLastOpenedMenuProc = NULL;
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

static int sEvent0dAsmCallInvocations = 0;

static void RunEventScrWithProc(const EventScr * scr, struct ExecTrace * tr, struct EventEngineProc * evProc)
{
    const EventScr * base = scr;
    const EventScr * p = base;
    int steps = 0;

    EXPECT(scr != NULL && evProc != NULL);
    while (steps++ < 2048)
    {
        u16 w0 = (u16)(p[0] & 0xFFFFu);
        u16 arg0 = (u16)((p[0] >> 16) & 0xFFFFu);
        u8 op = (u8)(w0 >> 8);
        u8 sz = (u8)((w0 >> 4) & 0xF);
        u8 sub = (u8)(w0 & 0xF);
        int words = (sz >= 2) ? (sz / 2) : 1;
        EXPECT(sz != 0);

        evProc->pEventCurrent = (const u16 *)p;

        /* Exercise REAL production src/event.c::EventEngine_CanStartSkip & EventEngine_StartSkip
         * driven by real src/hardware.c::_UpdateKeyStatus fresh START_BUTTON presses! */
        if (tr->startSkipArmed)
        {
            _UpdateKeyStatus(gKeyStatusPtr, 0);
            _UpdateKeyStatus(gKeyStatusPtr, START_BUTTON);
            if (EventEngine_CanStartSkip(evProc) && (gKeyStatusPtr->newKeys & START_BUTTON))
            {
                EventEngine_StartSkip(evProc);
            }
            else if ((evProc->evStateBits & EV_STATE_NOSKIP) != 0)
            {
                EXPECT(EventEngine_CanStartSkip(evProc) == FALSE);
                EXPECT((evProc->evStateBits & EV_STATE_SKIPPING) == 0);
                tr->skipBlockedByLock++;
            }
        }
        tr->noSkipLocked = ((evProc->evStateBits & EV_STATE_NOSKIP) != 0) ? 1 : 0;

        if (op == EV_CMD_END && (sub == EVSUBCMD_ENDA || sub == EVSUBCMD_ENDB))
            break;
        else if (op == EV_CMD_EVBITMODIFY)
        {
            int wasLocked = ((evProc->evStateBits & EV_STATE_NOSKIP) != 0) ? 1 : 0;
            u8 rc = Event10_ModifyEvBit(evProc);
            int nowLocked = ((evProc->evStateBits & EV_STATE_NOSKIP) != 0) ? 1 : 0;
            EXPECT(rc == EVC_ADVANCE_CONTINUE);
            if (!wasLocked && nowLocked)
                tr->evbitLocksEntered++;
            else if (wasLocked && !nowLocked)
                tr->evbitLocksCleared++;
            tr->noSkipLocked = nowLocked;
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
            EXPECT(Event02_EvBitAndIdMod(evProc) == EVC_ADVANCE_CONTINUE);
            p += words;
        }
        else if (op == EV_CMD_EVCHECK)
        {
            EXPECT(Event03_CheckEvBitOrId(evProc) == EVC_ADVANCE_CONTINUE);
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
                RunEventScrWithProc(target, tr, evProc);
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
            u16 encoded[4];
            uintptr_t fnAddr = (uintptr_t)p[1];
            u8 rc;
            EXPECT(fnAddr != 0 && fnAddr <= (uintptr_t)0x7FFFFFFFu);
            encoded[0] = w0;
            encoded[1] = arg0;
            encoded[2] = (u16)(fnAddr & 0xFFFFu);
            encoded[3] = (u16)((fnAddr >> 16) & 0xFFFFu);
            evProc->pEventCurrent = encoded;

            /* Simulate player holding A_BUTTON as the choice/confirm ASMC opens a menu so
             * real src/uimenu.c::StartMenuCore (newKeys = 0) + ProcessMenuSelectInput is
             * always exercised against held-A carry-over! */
            _UpdateKeyStatus(gKeyStatusPtr, A_BUTTON);
            sLastOpenedMenuProc = NULL;

            /* Execute REAL production src/eventscr.c::Event0D_AsmCall on the GBA-encoded
             * 4-halfword ASMC/ASMC2 command (ZERO copied suppression predicate!).
             * Event0D_AsmCall returns EVC_ADVANCE_CONTINUE when subcommand 1 (ASMC2) is
             * suppressed under EVENT_IS_SKIPPING(evProc), and invokes func(evProc) +
             * returns EVC_ADVANCE_YIELD otherwise. */
            sEvent0dAsmCallInvocations++;
            rc = Event0D_AsmCall(evProc);
            evProc->pEventCurrent = (const u16 *)p;
            if (rc == EVC_ADVANCE_CONTINUE)
            {
                tr->asmc2SkippedCount++;
                p += words;
                continue;
            }
            EXPECT(rc == EVC_ADVANCE_YIELD);
            if (evProc->proc_lockCnt > 0)
                DriveActiveMenuWithRealKeys(evProc, tr);
            p += words;
        }
        else if (op == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            if (EVENT_IS_SKIPPING(evProc))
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
            if ((s16)arg0 == -3)
            {
                /* Real src/eventscr.c::Event27_MapChange -> src/eventscr_utils.c::TriggerMapChanges
                 * -> src/bmtrick.c::ApplyMapChangesById + EnableMapChange! */
                EXPECT(Event27_MapChange(evProc) == EVC_ADVANCE_YIELD);
            }
            else if (sub == EVSUBCMD_TILECHANGE)
            {
                /* Direct TILECHANGE(id) runs real TriggerMapChanges -> ApplyMapChangesById + EnableMapChange. */
                TriggerMapChanges(arg0, FALSE, evProc);
            }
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
    tr->noSkipLocked = ((evProc->evStateBits & EV_STATE_NOSKIP) != 0) ? 1 : 0;
    EXPECT(steps < 2048);
}

static void RunEventScrEx(const EventScr * scr, struct ExecTrace * tr)
{
    struct EventEngineProc * prev = sActiveEvProc;
    struct EventEngineProc * evProc = (struct EventEngineProc *)Proc_Start(sHostEvProcScr, PROC_TREE_3);
    EXPECT(evProc != NULL);
    evProc->pCallback = NULL;
    evProc->pEventStart = (const u16 *)scr;
    evProc->pEventIdk = (const u16 *)scr;
    evProc->pEventCurrent = (const u16 *)scr;
    evProc->evStateBits = EV_STATE_0002;
    evProc->execType = EV_EXEC_CUTSCENE;
    evProc->chapterIndex = gPlaySt.chapterIndex;
    sActiveEvProc = evProc;
    RunEventScrWithProc(scr, tr, evProc);
    sActiveEvProc = prev;
    Proc_End(evProc);
}

/* Suite 3 routes all victory-trigger checks directly through REAL production
 * examples/restoration-of-grado/src/native_flags.c + src/eventinfo.c
 * (RunWaitEvents, SearchAvailableEvent, SearchNextAvailableEvent, StartEventFromInfo,
 * GetAvailableTileEventCommand, StartAvailableTileEvent, MaybeCallEndEvent) — ZERO
 * copied host dispatchers! */

static void DefeatAllRedEnemies(void)
{
    int i;
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD))
            u->state |= US_DEAD;
    }
}

static void ResetTriggeredEndTrace(void)
{
    sTriggeredEndMnc2 = -1;
    sTriggeredEndCredits = 0;
    sTriggeredCallEvents = 0;
    sTriggeredEndingCalls = 0;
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
    Proc_Init();
    ResetKeyStatus(gKeyStatusPtr);
    ResetMenuOverrides();
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gEventSlotQueue, 0, sizeof(gEventSlotQueue));
    gEventSlotCounter = 0u;
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&gGMData, 0, sizeof(gGMData));
    memset(sHostBwlStats, 0, sizeof(sHostBwlStats));
    memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
    gActiveUnit = NULL;
    sActiveEvProc = NULL;
    sLastOpenedMenuProc = NULL;
    sMenuQueueLen = 0;
    sMenuQueuePos = 0;
    sMenusOpenedCount = 0;
    sMenusOpenedWhileNoSkip = 0;
    sAutoExecCalledEvent = 0;
    sGameOverEventCalled = 0;
    sPendingTileChangeEvent = NULL;
    sOverrideMapChanges = NULL;
    ClearTraps();
    ResetTriggeredEndTrace();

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
    proc.proc_script = sHostEndingProbeScript;
    proc.pCharacterEnding = gCharacterEndingsByRoute[0];
    proc.pCharacterEndingBkp = gCharacterEndingsByRoute[0];
    for (;;)
    {
        EXPECT(safety++ < 128);
        proc.proc_scrCur = NULL;
        LoadNextCharacterEnding(&proc);
        if (proc.proc_scrCur == &sHostEndingProbeScript[0])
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
 * Exercises REAL src/event.c (EventEngine_CanStartSkip / StartSkip), REAL
 * src/eventscr.c (Event10_ModifyEvBit / Event0D_AsmCall / Event02 / Event03),
 * REAL src/hardware.c (_UpdateKeyStatus), and REAL src/uimenu.c (StartMenuCore
 * newKeys=0, Menu_OnIdle, ProcessMenuDpadInput, ProcessMenuSelectInput) — testing
 * START during choices, HELD A rejection, B-block on choice / B-cancel on confirm,
 * and FRESH A confirm!
 * (Direct endingSceneEvents calls here are scoped strictly to skip-safety &
 * ending-transition coverage; Suite 3 tests legal production objective triggers.)
 * ========================================================================= */
static int sSkipChaptersVerified = 0;
static int sSkipChoiceLocksVerified = 0;
static int sSkipTotalTextSkipped = 0;
static int sSkipTotalBlockedSteps = 0;
static int sSkipAsmc2NegControlPassed = 0;
static u32 sSkipMandatoryEndingGold = 0;

static int CheckSkipSafeEndingCleared(int ch, enum GradoStateSymbol clearFlag, const struct ExecTrace * tr)
{
    u16 val = 0;
    if (tr->noSkipLocked != 0)
        return 0;
    if (GradoState_ReadSymbol(clearFlag, (unsigned int)ch, &val) != GRADO_STATE_VALUE_VALID || val != 1)
        return 0;
    if (ch < GRADO_CHAPTER_CHFINAL)
        return (tr->mnc2Target == ch + 1) ? 1 : 0;
    return (tr->hitCredits == 1) ? 1 : 0;
}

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
    /* CH-02 exercises B-block on choice (-2), select COUNCIL (1), B-cancel confirm (-1),
     * re-select COUNCIL (1), fresh A confirm Yes (0)! */
    const int kCh02FullInputSeq[5]  = { -2, 1, -1, 1, 0 };
    const int kChooseOpt1Confirm[2] = { 1, 0 }; /* 2nd choice + Yes */
    const int kChooseDualConfirm[4] = { 1, 0, 1, 0 }; /* Med LIMITED + Yes, Data JOINT + Yes */
    const int kChooseDirCentral[2]  = { 0, 0 }; /* CENTRAL + Yes */
    struct ExecTrace tr;
    u16 val = 0;
    int ch;

    ResetCampaignStart();
    sMenuHeldARejectedCount = 0;
    sMenuStartBlockedCount = 0;
    sMenuFreshAConfirmedCount = 0;
    sMenuBBlockedCount = 0;
    sMenuBCancelledCount = 0;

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
            QueueMenus(kCh02FullInputSeq, 5);
            memset(&tr, 0, sizeof(tr));
            tr.mnc2Target = -1;
            tr.startSkipArmed = 1;
            RunEventScrEx(t2, &tr);
            EXPECT(tr.evbitLocksEntered >= 1);
            EXPECT(tr.evbitLocksCleared >= 1);
            EXPECT(tr.noSkipLocked == 0);
            EXPECT(tr.skipBlockedByLock > 0);
            EXPECT(sMenusOpenedCount == menusBefore + 4); /* choice -> confirm(B-cancel) -> choice -> confirm(Yes) */
            EXPECT(sMenusOpenedWhileNoSkip == lockedMenusBefore + 4);
            EXPECT(sMenuBBlockedCount >= 1);
            EXPECT(sMenuBCancelledCount >= 1);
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

        /* 3. Ending-transition skip-safety check under active START-skip! */
        menusBefore = sMenusOpenedCount;
        lockedMenusBefore = sMenusOpenedWhileNoSkip;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.startSkipArmed = 1;
        RunEventScrEx(eg->endingSceneEvents, &tr);
        EXPECT(tr.asmc2SkippedCount == 0);
        sSkipTotalTextSkipped += tr.textSkippedCount;
        sSkipTotalBlockedSteps += tr.skipBlockedByLock;

        /* Verify clear flag & MNC2/MNC4 transition ALWAYS persisted even under START-skip! */
        EXPECT(CheckSkipSafeEndingCleared(ch, kClearFlags[ch], &tr) == 1);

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
    EXPECT(sMenuHeldARejectedCount >= 22);
    EXPECT(sMenuStartBlockedCount >= 22);
    EXPECT(sMenuFreshAConfirmedCount >= 21);
    EXPECT(sMenuBBlockedCount >= 1);
    EXPECT(sMenuBCancelledCount >= 1);
    EXPECT(sSkipMandatoryEndingGold >= 15000u);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID
           && val == GRADO_DIR_CENTRAL);

    /* Negative control: mutate production CH-03 mandatory clear/reward ASMC(GradoCh03_RecordClear)
     * from subcommand 0 (ASMC) to subcommand 1 (ASMC2 / EvtAsmCallEnableSkip) and execute via REAL
     * production src/eventscr.c::Event0D_AsmCall:
     *  - Subcommand 0 (ASMC): Event0D_AsmCall executes in BOTH normal and EV_STATE_SKIPPING modes.
     *  - Subcommand 1 (ASMC2) without START-skip: Event0D_AsmCall executes (sets clear flag + awards +1500G).
     *  - Subcommand 1 (ASMC2) under active START-skip: Event0D_AsmCall suppresses subcommand 1
     *    (returning EVC_ADVANCE_CONTINUE) so clear flag & reward are omitted even though MNC2 still
     *    advances — and CheckSkipSafeEndingCleared catches it! */
    {
        const EventScr * orig = GetChapterEventDataPointer(CHAPTER_L_3)->endingSceneEvents;
        EventScr mutated[256];
        int len = 0;
        int mutatedCount = 0;
        u32 goldBefore;

        EXPECT(orig != NULL);
        while (len < 250)
        {
            u16 w0 = (u16)(orig[len] & 0xFFFFu);
            u8 op = (u8)(w0 >> 8);
            u8 sz = (u8)((w0 >> 4) & 0xF);
            u8 sub = (u8)(w0 & 0xF);
            int words = (sz >= 2) ? (sz / 2) : 1;
            int wi;
            EXPECT(sz != 0 && len + words < 256);
            for (wi = 0; wi < words; wi++)
                mutated[len + wi] = orig[len + wi];
            if (op == EV_CMD_ASMC && orig[len + 1] == (EventScr)(uintptr_t)GradoCh03_RecordClear)
            {
                EXPECT(sub == 0x0);
                mutated[len] = (mutated[len] & ~(EventScr)0xFu) | (EventScr)0x1u;
                mutatedCount++;
            }
            len += words;
            if (op == EV_CMD_END && (sub == EVSUBCMD_ENDA || sub == EVSUBCMD_ENDB))
                break;
        }
        EXPECT(mutatedCount == 1);

        /* Baseline non-skipping control for unmutated ASMC (subcmd 0): executes via Event0D_AsmCall. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = CHAPTER_L_3;
        ClearNonBlueUnits();
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        goldBefore = gPlaySt.partyGoldAmount;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.startSkipArmed = 0;
        RunEventScrEx(orig, &tr);
        EXPECT(tr.asmc2SkippedCount == 0);
        EXPECT(CheckSkipSafeEndingCleared(CHAPTER_L_3, GRADO_FLAG_CH03_CLEAR, &tr) == 1);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1500u);

        /* Non-skipping control for mutated ASMC2 (subcmd 1): Event0D_AsmCall executes normally when EVENT_IS_SKIPPING is false. */
        ResetCampaignStart();
        gPlaySt.chapterIndex = CHAPTER_L_3;
        ClearNonBlueUnits();
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        goldBefore = gPlaySt.partyGoldAmount;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.startSkipArmed = 0;
        RunEventScrEx(mutated, &tr);
        EXPECT(tr.asmc2SkippedCount == 0);
        EXPECT(CheckSkipSafeEndingCleared(CHAPTER_L_3, GRADO_FLAG_CH03_CLEAR, &tr) == 1);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore + 1500u);

        /* Active START-skip negative control for mutated ASMC2 (subcmd 1): real Event0D_AsmCall suppresses it! */
        ResetCampaignStart();
        gPlaySt.chapterIndex = CHAPTER_L_3;
        ClearNonBlueUnits();
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        goldBefore = gPlaySt.partyGoldAmount;
        memset(&tr, 0, sizeof(tr));
        tr.mnc2Target = -1;
        tr.startSkipArmed = 1;
        RunEventScrEx(mutated, &tr);
        EXPECT(tr.asmc2SkippedCount == 1);
        EXPECT(tr.mnc2Target == CHAPTER_L_4);
        EXPECT(CheckSkipSafeEndingCleared(CHAPTER_L_3, GRADO_FLAG_CH03_CLEAR, &tr) == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH03_CLEAR, CHAPTER_L_3, &val) == GRADO_STATE_VALUE_VALID && val == 0);
        EXPECT(gPlaySt.partyGoldAmount == goldBefore);
        sSkipAsmc2NegControlPassed = 1;
    }
    EXPECT(sEvent0dAsmCallInvocations >= 40);
    EXPECT(sSkipAsmc2NegControlPassed == 1);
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
 *          All 20 Mandatory Chapters via Real Production Objective Triggers
 *          + Blocked-Objective Negative Controls + 3-Difficulty Scaling!)
 * ========================================================================= */
static int sAdversarialMandatoryChapters = 0;
static int sAdversarialBlockedNegControls = 0;
static int sAdversarialEndingCards = 0;
static int sDifficultyMonotonicOk = 0;

static void AssertObjectiveBlocked(void)
{
    EXPECT(CheckFlag(EVFLAG_WIN) == 0);
    EXPECT(sTriggeredEndMnc2 == -1);
    EXPECT(sTriggeredEndCredits == 0);
    sAdversarialBlockedNegControls++;
}

static void ClearBossDefeatObjective(u8 bossPid, int expectedNextCh, int expectCredits)
{
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    struct Unit * boss = GetUnitFromCharId(bossPid);
    EXPECT(amelia != NULL && boss != NULL);
    gActiveUnit = amelia;

    /* Blocked-objective negative control: boss still alive -> real RunWaitEvents MUST NOT clear! */
    ResetTriggeredEndTrace();
    RunWaitEvents();
    AssertObjectiveBlocked();

    /* Legal production victory trigger: defeat boss via real DisplayDefeatTalkForPid (sets EVFLAG_DEFEAT_BOSS)
     * -> real RunWaitEvents (native_flags.c -> eventinfo.c SearchAvailableEvent -> EvCheck01_AFEV) -> Ending! */
    DisplayDefeatTalkForPid(bossPid);
    EXPECT(CheckFlag(EVFLAG_DEFEAT_BOSS) == 1);
    boss->state |= US_DEAD;
    ResetTriggeredEndTrace();
    RunWaitEvents();
    if (expectCredits)
        EXPECT(sTriggeredEndCredits == 1);
    else
        EXPECT(sTriggeredEndMnc2 == expectedNextCh);
    EXPECT(CheckFlag(EVFLAG_WIN) == 1);
}

static void ClearDefeatAllObjective(int expectedNextCh)
{
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    gActiveUnit = amelia;

    /* Blocked-objective negative control: red enemies still alive -> real RunWaitEvents MUST NOT clear! */
    EXPECT(AreAnyEnemyUnitDead() == 1);
    ResetTriggeredEndTrace();
    RunWaitEvents();
    AssertObjectiveBlocked();

    /* Legal production victory trigger: defeat all enemies -> real RunWaitEvents sets EVFLAG_DEFEAT_ALL
     * -> eventinfo.c SearchAvailableEvent -> EvCheck01_AFEV DefeatAll -> Ending -> MNC2! */
    DefeatAllRedEnemies();
    EXPECT(AreAnyEnemyUnitDead() == 0);
    ResetTriggeredEndTrace();
    RunWaitEvents();
    EXPECT(sTriggeredEndMnc2 == expectedNextCh);
    EXPECT(CheckFlag(EVFLAG_WIN) == 1);
}

static void ClearSeizeObjective(s8 seizeX, s8 seizeY, s8 blockedX, s8 blockedY, int expectedNextCh)
{
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL && CanUnitSeize(amelia) == 1);
    gActiveUnit = amelia;

    /* Blocked-objective negative control: non-seize tile -> real GetAvailableTileEventCommand &
     * StartAvailableTileEvent & MaybeCallEndEvent MUST NOT clear! */
    amelia->xPos = blockedX;
    amelia->yPos = blockedY;
    ResetTriggeredEndTrace();
    EXPECT(GetAvailableTileEventCommand(blockedX, blockedY) != TILE_COMMAND_SEIZE);
    StartAvailableTileEvent(blockedX, blockedY);
    MaybeCallEndEvent();
    AssertObjectiveBlocked();

    /* Legal production victory trigger: Amelia seizes via real GetAvailableTileEventCommand ->
     * StartAvailableTileEvent (native_flags.c -> eventinfo.c SearchAvailableEvent -> EvCheck05_LOCA)
     * -> EVFLAG_WIN -> MaybeCallEndEvent -> CallEndEvent -> Ending -> MNC2! */
    amelia->xPos = seizeX;
    amelia->yPos = seizeY;
    ResetTriggeredEndTrace();
    EXPECT(GetAvailableTileEventCommand(seizeX, seizeY) == TILE_COMMAND_SEIZE);
    StartAvailableTileEvent(seizeX, seizeY);
    MaybeCallEndEvent();
    EXPECT(sTriggeredEndMnc2 == expectedNextCh);
    EXPECT(CheckFlag(EVFLAG_WIN) == 1);
}

static void RunSuite3_AdversarialSoftlockAndDifficulty(void)
{
    struct ExecTrace tr;
    struct Unit * amelia;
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

    /* 3.2 Combined worst-case adversarial failure playthrough driven EXCLUSIVELY via
     *     each chapter's legal production objective trigger (ZERO direct ending calls!):
     *   - Skip ALL optional recruits (Reva, Odo, Perrin, Rein, Vera, Falk, Halric, Elna, Artur)
     *   - Retire ALL 4 core axes immediately upon arrival (Duessel, Natasha, Knoll, Cormag)
     *   - Permadeath returning allies (Franz, Vanessa, Neimi, Colm, Gerik, Marisa, Tethys, Saleh, Ewan, Tana, L'Arachel, Dozla)
     *   - Open ZERO chests, visit ZERO optional villages, skip CH-05X & CH-18X
     *   - Pick worst-case shop-closing / isolation choices (RENAIS=DECLINE, SALTROAD=SUPPRESS)
     *   - Lose CH-00 cortege & all 4 CH-04 civilians
     *   -> MUST STILL clear every mandatory chapter through CH-FINAL -> MNC4 -> CharacterEndings with Amelia solo! */
    ResetCampaignStart();
    gPlaySt.chapterStateBits = PLAY_FLAG_HARD;
    sAutoExecCalledEvent = 1;

    /* CH-00 (DefeatBoss): lose cortege, retire Duessel & Natasha immediately, defeat BOSS-CH00-RAIDER! */
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    GradoCh00_InitOpeningState();
    ClearUnit(GetUnitFromCharId(GRADO_CHAR_CORTEGE));
    GradoCh00_CheckCortegeStatus();
    SimulateCoreRetreat(GRADO_CHAR_DUESSEL);
    SimulateCoreRetreat(GRADO_CHAR_NATASHA);
    ClearBossDefeatObjective(GRADO_CHAR_BOSS_CH00_RAIDER, CHAPTER_L_1, 0);
    sAdversarialMandatoryChapters++;

    /* CH-01 (DefeatAll): skip both villages (no Reva!), defeat all enemies! */
    gPlaySt.chapterIndex = CHAPTER_L_1;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh01_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_REVA) == NULL);
    ClearDefeatAllObjective(CHAPTER_L_2);
    sAdversarialMandatoryChapters++;

    /* CH-02 (Seize(14,1)): skip Odo/Perrin, LOCAL legitimacy via Turn 2 prompt, Amelia seizes (14,1), retire Knoll! */
    gPlaySt.chapterIndex = CHAPTER_L_2;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh02_InitOpeningState();
    {
        const int localMenu[2] = { 2, 0 }; /* LOCAL + Yes */
        const EventScr * t2 = FindTurnEvent(CHAPTER_L_2, 2, FACTION_BLUE);
        EXPECT(t2 != NULL);
        QueueMenus(localMenu, 2);
        memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
        RunEventScrEx(t2, &tr);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &val) == GRADO_STATE_VALUE_VALID
               && val == GRADO_LEGITIMACY_LOCAL);
    }
    ClearSeizeObjective(14, 1, 7, 10, CHAPTER_L_3);
    SimulateCoreRetreat(GRADO_CHAR_KNOLL);
    sAdversarialMandatoryChapters++;

    /* CH-03 (DefeatAll): retire Cormag immediately, defeat all enemies! */
    gPlaySt.chapterIndex = CHAPTER_L_3;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh03_InitOpeningState();
    SimulateCoreRetreat(GRADO_CHAR_CORMAG);
    ClearDefeatAllObjective(CHAPTER_L_4);
    sAdversarialMandatoryChapters++;

    /* CH-04 (Escape AREA(0,3..5) + GradoCh04_IsEvacuationComplete): skip Rein, lose all 4 civilians! */
    gPlaySt.chapterIndex = CHAPTER_L_4;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh04_InitOpeningState();
    ClearUnit(GetUnitFromCharId(GRADO_CHAR_CH04_CIV_01));
    ClearUnit(GetUnitFromCharId(GRADO_CHAR_CH04_CIV_02));
    ClearUnit(GetUnitFromCharId(GRADO_CHAR_CH04_CIV_03));
    ClearUnit(GetUnitFromCharId(GRADO_CHAR_CH04_CIV_04));
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL);
    /* Blocked-objective negative control: Amelia NOT on escape tile (0,3..5) -> MUST NOT clear! */
    amelia->xPos = 2;
    amelia->yPos = 4;
    gActiveUnit = amelia;
    ResetTriggeredEndTrace();
    EXPECT(GradoCh04_IsEvacuationComplete() == 0);
    RunWaitEvents();
    AssertObjectiveBlocked();
    /* Legal production victory trigger: Amelia (sole remaining blue unit) reaches escape tile (0,4)
     * -> real RunWaitEvents -> eventinfo.c SearchAvailableEvent -> EvCheck0B_AREA EscapeTile -> Ending -> MNC2(CH05)! */
    amelia->xPos = 0;
    amelia->yPos = 4;
    gActiveUnit = amelia;
    ResetTriggeredEndTrace();
    RunWaitEvents();
    EXPECT(sTriggeredEndMnc2 == GRADO_CHAPTER_CH05);
    EXPECT(CheckFlag(EVFLAG_WIN) == 1);
    EXPECT((amelia->state & (US_DEAD | US_NOT_DEPLOYED | US_BIT16)) == 0); /* restored for CH-05! */
    sAdversarialMandatoryChapters++;

    /* CH-05 (Seize(15,5)): skip Vera & Lyon's Box -> skips optional CH-05X straight to CH-06! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH05;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh05_InitOpeningState();
    EXPECT(GradoCh05_IsCh05xUnlocked() == 0);
    ClearSeizeObjective(15, 5, 2, 2, GRADO_CHAPTER_CH06);
    sAdversarialMandatoryChapters++;

    /* CH-06 (Seize(17,6)): permadeath all 4 Renais allies, RENAIS=DECLINE! */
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
        ClearSeizeObjective(17, 6, 2, 2, GRADO_CHAPTER_CH07);
    }
    sAdversarialMandatoryChapters++;

    /* CH-07 (DefeatBoss BOSS-CH07-DELVIN): Cormag retired -> Falk cannot be recruited, still clears! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH07;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh07_InitOpeningState();
    gActiveUnit = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(GradoCh07_TryRecruitFalk() == 0);
    ClearBossDefeatObjective(GRADO_CHAR_BOSS_CH07_DELVIN, GRADO_CHAPTER_CH08, 0);
    sAdversarialMandatoryChapters++;

    /* CH-08 (Seize(13,4)): skip Halric, permadeath Gerik/Marisa/Tethys, SALTROAD=SUPPRESS! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH08;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh08_InitOpeningState();
    SimulateOrdinaryPermadeath(GRADO_CHAR_GERIK, GRADO_CHAPTER_CH08);
    SimulateOrdinaryPermadeath(GRADO_CHAR_MARISA, GRADO_CHAPTER_CH08);
    SimulateOrdinaryPermadeath(GRADO_CHAR_TETHYS, GRADO_CHAPTER_CH08);
    {
        const int suppressMenu[2] = { 0, 0 };
        QueueMenus(suppressMenu, 2);
        ClearSeizeObjective(13, 4, 2, 2, GRADO_CHAPTER_CH09);
    }
    sAdversarialMandatoryChapters++;

    /* CH-09 (DefeatAll): skip Elna! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH09;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH09)->beginningSceneEvents, &tr);
    ClearDefeatAllObjective(GRADO_CHAPTER_CH10);
    sAdversarialMandatoryChapters++;

    /* CH-10 (DefeatAll): TRUTH=SEALED! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH10;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH10)->beginningSceneEvents, &tr);
    {
        const int opt2[2] = { 2, 0 };
        QueueMenus(opt2, 2);
        ClearDefeatAllObjective(GRADO_CHAPTER_CH11);
    }
    sAdversarialMandatoryChapters++;

    /* CH-11 (Delivery AREA + Seize_(18,6)): blocked seize before wagon arrives -> legal delivery + seize! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH11;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH11)->beginningSceneEvents, &tr);
    {
        struct Unit * wagon = GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON);
        const int opt2[2] = { 2, 0 };
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(wagon != NULL && amelia != NULL);
        /* Blocked-objective negative control: Seize depot (18,6) BEFORE grain wagon arrives -> MUST NOT clear! */
        amelia->xPos = 18;
        amelia->yPos = 6;
        gActiveUnit = amelia;
        ResetTriggeredEndTrace();
        EXPECT(GetAvailableTileEventCommand(18, 6) == TILE_COMMAND_SEIZE);
        StartAvailableTileEvent(18, 6); /* invokes TrySeizeDepot, which clears EVFLAG_WIN! */
        MaybeCallEndEvent();
        AssertObjectiveBlocked();
        /* Legal production delivery trigger: wagon enters delivery AREA -> real RunWaitEvents sets delivered! */
        wagon->xPos = 18;
        wagon->yPos = 6;
        gActiveUnit = wagon;
        RunWaitEvents();
        EXPECT(GradoCh11_IsGrainDelivered() == 1);
        /* Now Amelia seizes depot (18,6) via real StartAvailableTileEvent + MaybeCallEndEvent -> Ending -> MNC2(CH12)! */
        QueueMenus(opt2, 2);
        gActiveUnit = amelia;
        ResetTriggeredEndTrace();
        EXPECT(GetAvailableTileEventCommand(18, 6) == TILE_COMMAND_SEIZE);
        StartAvailableTileEvent(18, 6);
        MaybeCallEndEvent();
        EXPECT(sTriggeredEndMnc2 == GRADO_CHAPTER_CH12);
        EXPECT(CheckFlag(EVFLAG_WIN) == 1);
    }
    sAdversarialMandatoryChapters++;

    /* CH-12 (DefeatBoss BOSS-NEWLYON): permadeath Saleh & Ewan! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH12;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH12)->beginningSceneEvents, &tr);
    SimulateOrdinaryPermadeath(GRADO_CHAR_SALEH, GRADO_CHAPTER_CH12);
    SimulateOrdinaryPermadeath(GRADO_CHAR_EWAN, GRADO_CHAPTER_CH12);
    ClearBossDefeatObjective(GRADO_CHAR_BOSS_NEWLYON, GRADO_CHAPTER_CH13, 0);
    sAdversarialMandatoryChapters++;

    /* CH-13 (DefeatAll): permadeath Tana! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH13;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH13)->beginningSceneEvents, &tr);
    SimulateOrdinaryPermadeath(GRADO_CHAR_TANA, GRADO_CHAPTER_CH13);
    {
        const int opt2[2] = { 2, 0 };
        QueueMenus(opt2, 2);
        ClearDefeatAllObjective(GRADO_CHAPTER_CH14);
    }
    sAdversarialMandatoryChapters++;

    /* CH-14 (Seize(16,2))! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH14;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(&tr, 0, sizeof(tr)); tr.mnc2Target = -1;
    RunEventScrEx(GetChapterEventDataPointer(GRADO_CHAPTER_CH14)->beginningSceneEvents, &tr);
    {
        const int opt2[2] = { 2, 0 };
        QueueMenus(opt2, 2);
        ClearSeizeObjective(16, 2, 2, 2, GRADO_CHAPTER_CH15);
    }
    sAdversarialMandatoryChapters++;

    /* CH-15 (Escort AREA(14..16, 4..6) + Seize(15,5) / DefeatAll gate): Natasha & Knoll retired! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH15;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh15_InitOpeningState();
    SimulateOrdinaryPermadeath(GRADO_CHAR_LARACHEL, GRADO_CHAPTER_CH15);
    SimulateOrdinaryPermadeath(GRADO_CHAR_DOZLA, GRADO_CHAPTER_CH15);
    {
        struct Unit * envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(envoy != NULL && amelia != NULL);
        /* Blocked-objective negative control: defeating all enemies BEFORE envoy reaches temple
         * MUST NOT clear CH-15 (real RunWaitEvents -> EventScr_GradoCh15_DefeatAll clears EVFLAG_WIN)! */
        DefeatAllRedEnemies();
        gActiveUnit = amelia;
        ResetTriggeredEndTrace();
        RunWaitEvents();
        AssertObjectiveBlocked();
        /* Legal production trigger: envoy enters temple AREA(14..16, 4..6) -> real RunWaitEvents fires
         * EvCheck0B_AREA (records arrival) then SearchNextAvailableEvent -> EvCheck01_AFEV DefeatAll -> Ending! */
        envoy->xPos = 15;
        envoy->yPos = 5;
        gActiveUnit = envoy;
        ResetTriggeredEndTrace();
        RunWaitEvents();
        EXPECT(sTriggeredEndMnc2 == GRADO_CHAPTER_CH16);
        /* With Natasha & Knoll retired, production contract records ABSENT flags & substitutes LIMITED / JOINT! */
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_MED_NATASHA_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH15_DATA_KNOLL_ABSENT, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_MED_LIMITED);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_RAUSTEN_DATA_JOINT);
    }
    sAdversarialMandatoryChapters++;

    /* CH-16 (DefeatAll)! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH16;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh16_InitOpeningState();
    ClearDefeatAllObjective(GRADO_CHAPTER_CH17);
    sAdversarialMandatoryChapters++;

    /* CH-17 (DefeatAll)! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH17;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh17_InitOpeningState();
    ClearDefeatAllObjective(GRADO_CHAPTER_CH18);
    sAdversarialMandatoryChapters++;

    /* CH-18 (DefeatAll): skip CH-18X, choose RECKONING! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH18;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoCh18_InitOpeningState();
    GradoCh18_ResolveRoderich(GRADO_RODERICH_KILLED);
    GradoCh18_ResolveLund(GRADO_LUND_ESCAPED);
    {
        const int dirReckoning[2] = { 3, 0 }; /* RECKONING + Yes */
        QueueMenus(dirReckoning, 2);
        ClearDefeatAllObjective(GRADO_CHAPTER_CHFINAL); /* Skipped optional CH-18X! */
    }
    sAdversarialMandatoryChapters++;

    /* CH-FINAL (AFEV(EVFLAG_WIN, EventScr_GradoChFinal_Ending, EVFLAG_DEFEAT_BOSS)):
     * Blocked control with BOSS-DREAM alive, then legal clear via DisplayDefeatTalkForPid(BOSS-DREAM)
     * -> EVFLAG_DEFEAT_BOSS -> miscBasedEvents AFEV -> EventScr_GradoChFinal_Ending -> MNC4! */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL;
    ClearNonBlueUnits(); memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    GradoChFinal_InitOpeningState();
    ClearBossDefeatObjective(GRADO_CHAR_BOSS_DREAM, -1, 1);
    EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ELITE, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_CLEAR, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == 1);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val == GRADO_DIR_RECKONING);
    sAdversarialMandatoryChapters++;

    sAutoExecCalledEvent = 0;

    /* Confirm CharacterEndings runs cleanly with ZERO paired cards and valid solo/permadeath cards! */
    sAdversarialEndingCards = RunCharacterEndingsCount(&paired, &solo);
    EXPECT(paired == 0);
    EXPECT(solo >= 1);
    EXPECT(sAdversarialMandatoryChapters == 20);
    EXPECT(sAdversarialBlockedNegControls >= 20);

    /* 3.3 Explicit CH-04 partial-evacuation negative control AND native_flags.c::RunWaitEvents
     *     override check:
     *       (a) If a second deployed ally remains when Amelia escapes via (0,4), CH-04 MUST NOT clear!
     *       (b) When the last remaining ally then retires after Amelia escaped, real native_flags.c::RunWaitEvents
     *           takes the GradoCh04_IsEvacuationComplete() -> CallEndEvent() path instead of ForceGameOver()! */
    ResetCampaignStart();
    sAutoExecCalledEvent = 1;
    gPlaySt.chapterIndex = CHAPTER_L_4;
    GradoCh04_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    EXPECT(amelia != NULL && GradoCh04_CountRemainingBlueUnits() > 1);
    amelia->xPos = 0;
    amelia->yPos = 4;
    gActiveUnit = amelia;
    ResetTriggeredEndTrace();
    RunWaitEvents();
    EXPECT(GradoCh04_IsEvacuationComplete() == 0);
    AssertObjectiveBlocked();
    {
        int bi;
        for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
        {
            struct Unit * bu = GetUnit(bi);
            if (UNIT_IS_VALID(bu) && bu != amelia && (bu->state & US_UNAVAILABLE) == 0)
            {
                bu->state |= US_DEAD;
            }
        }
        EXPECT(CountAvailableBlueUnits() == 0);
        EXPECT(GradoCh04_IsEvacuationComplete() == 1);
        ResetTriggeredEndTrace();
        RunWaitEvents();
        EXPECT(sGameOverEventCalled == 0);
        EXPECT(CheckFlag(EVFLAG_GAMEOVER) == 0);
        EXPECT(CheckFlag(EVFLAG_WIN) == 1);
        EXPECT(sTriggeredEndMnc2 == GRADO_CHAPTER_CH05);
    }
    sAutoExecCalledEvent = 0;

    /* 3.4 Explicit closed-shop check: active Natasha selecting MED=REFUSE closes CH-15 shop without softlock! */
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
 *          via Real CallTileChangeEvent -> EventScr_TriggerQueuedTileChanges ->
 *          Event27_MapChange -> TriggerMapChanges -> ApplyMapChangesById!)
 * ========================================================================= */
static int sMapChangeChaptersChecked = 0;
static int sMapChangeEntriesVerified = 0;
static int sMapChangeNegControls = 0;
static int sMapChangeNonZeroTilesApplied = 0;
static int sMapChangeZeroTilesPreserved = 0;
static int sMapChangeAllZeroRejected = 0;

static u16 HostMapSentinel(int x, int y)
{
    /* Distinct non-zero sentinel per (x, y) outside all real metatile IDs (0x0004/0x0050/0x0080/0x0DAC). */
    return (u16)(0xBEE0u ^ ((u16)y << 5) ^ (u16)x);
}

static int ApplyAndVerifyMapChangeThroughProductionPath(
    const struct MapChange * mc,
    int * outNonZeroApplied,
    int * outZeroPreserved)
{
    int x, y;
    int nonZero = 0;
    int zeroPreserved = 0;
    const u16 * tileData = (const u16 *)mc->data;

    ClearTraps();
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gEventSlotQueue, 0, sizeof(gEventSlotQueue));
    sPendingTileChangeEvent = NULL;

    for (y = 0; y < 24; y++)
        for (x = 0; x < 24; x++)
            sTestBmMapBaseTileRows[y][x] = HostMapSentinel(x, y);

    /* Execute REAL production chain:
     *   src/event.c::CallTileChangeEvent -> EventScr_TriggerQueuedTileChanges ->
     *   src/eventscr.c::Event27_MapChange -> src/eventscr_utils.c::TriggerMapChanges ->
     *   src/bmtrick.c::ApplyMapChangesById + EnableMapChange! */
    CallTileChangeEvent((u16)mc->id);
    EXPECT(sPendingTileChangeEvent != NULL);
    EXPECT(gEventSlots[0xD] == 1u && gEventSlotQueue[0] == (u32)mc->id);
    FlushPendingTileChangeEvent();
    EXPECT(IsMapChangeEnabled(mc->id) == TRUE);

    for (y = 0; y < 24; y++)
    {
        for (x = 0; x < 24; x++)
        {
            u16 actual = sTestBmMapBaseTileRows[y][x];
            u16 sent = HostMapSentinel(x, y);
            int inRect = (x >= mc->xOrigin && x < mc->xOrigin + mc->xSize
                          && y >= mc->yOrigin && y < mc->yOrigin + mc->ySize);
            if (inRect)
            {
                u16 expected = tileData[(y - mc->yOrigin) * mc->xSize + (x - mc->xOrigin)];
                if (expected != 0)
                {
                    if (actual != expected)
                        return 0;
                    nonZero++;
                }
                else
                {
                    if (actual != sent)
                        return 0;
                    zeroPreserved++;
                }
            }
            else
            {
                if (actual != sent)
                    return 0;
            }
        }
    }

    if (outNonZeroApplied != NULL)
        *outNonZeroApplied = nonZero;
    if (outZeroPreserved != NULL)
        *outZeroPreserved = zeroPreserved;

    /* Reject any MapChange that fails to replace at least one non-zero base tile! */
    return (nonZero >= 1) ? 1 : 0;
}

static void RunSuite5_ExhaustiveMapChanges(void)
{
    int ch;
    ResetCampaignStart();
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
            int nz = 0, zp = 0;
            EXPECT(mc->id == expectedId);
            EXPECT(mc->data != NULL);
            EXPECT(mc->xSize >= 1 && mc->ySize >= 1);
            EXPECT(IsMapChangeInBounds(mc));
            EXPECT(GetMapChange(mc->id) == mc);
            resolved = GetMapChangeIdAt(mc->xOrigin, mc->yOrigin);
            EXPECT(resolved == mc->id);
            EXPECT(ApplyAndVerifyMapChangeThroughProductionPath(mc, &nz, &zp) == 1);
            EXPECT(nz >= 1);
            sMapChangeNonZeroTilesApplied += nz;
            sMapChangeZeroTilesPreserved += zp;
            expectedId++;
            sMapChangeEntriesVerified++;
            mc++;
        }

        /* Negative control: corner tile (0,0) has no map change in any Grado chapter */
        EXPECT(GetMapChangeIdAt(0, 0) == -1);
        sMapChangeNegControls++;
        sMapChangeChaptersChecked++;
    }

    /* Negative control: all-zero replacement tile array run through the EXACT SAME
     * production CallTileChangeEvent -> Event27_MapChange -> TriggerMapChanges ->
     * ApplyMapChangesById path MUST leave all sentinels unchanged and be REJECTED! */
    {
        static const u16 sAllZeroTiles[4] = { 0, 0, 0, 0 };
        static const struct MapChange sAllZeroMapChanges[] = {
            { .id = 0, .xOrigin = 4, .yOrigin = 4, .xSize = 2, .ySize = 2, .data = sAllZeroTiles },
            { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
        };
        int nz = -1, zp = -1;
        gPlaySt.chapterIndex = CHAPTER_L_1;
        sOverrideMapChanges = sAllZeroMapChanges;
        EXPECT(ApplyAndVerifyMapChangeThroughProductionPath(&sAllZeroMapChanges[0], &nz, &zp) == 0);
        EXPECT(nz == 0 && zp == 4);
        sOverrideMapChanges = NULL;
        sMapChangeAllZeroRejected = 1;
    }

    EXPECT(sMapChangeChaptersChecked == 22);
    EXPECT(sMapChangeEntriesVerified >= 36);
    EXPECT(sMapChangeNonZeroTilesApplied >= 38);
    EXPECT(sMapChangeZeroTilesPreserved >= 3); /* CH-01 IDs 0,1 and CH-04 ID 0 preserve upper plains tile */
    EXPECT(sMapChangeNegControls == 22);
    EXPECT(sMapChangeAllZeroRejected == 1);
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
    printf("    \"production_event_handlers_linked\": true,\n");
    printf("    \"production_event0d_asmcall_linked\": true,\n");
    printf("    \"event0d_asmcall_invocations\": %d,\n", sEvent0dAsmCallInvocations);
    printf("    \"chapters_verified\": %d,\n", sSkipChaptersVerified);
    printf("    \"irreversible_choice_locks_verified\": %d,\n", sSkipChoiceLocksVerified);
    printf("    \"text_boxes_skipped_safely\": %d,\n", sSkipTotalTextSkipped);
    printf("    \"start_skip_attempts_blocked_during_choices\": %d,\n", sSkipTotalBlockedSteps);
    printf("    \"held_a_confirmations_rejected\": %d,\n", sMenuHeldARejectedCount);
    printf("    \"start_blocked_during_open_menus\": %d,\n", sMenuStartBlockedCount);
    printf("    \"fresh_a_confirmations_accepted\": %d,\n", sMenuFreshAConfirmedCount);
    printf("    \"b_blocked_on_primary_choice\": %d,\n", sMenuBBlockedCount);
    printf("    \"b_cancelled_on_confirm_loop\": %d,\n", sMenuBCancelledCount);
    printf("    \"asmc2_skip_negative_control_passed\": %s,\n", sSkipAsmc2NegControlPassed ? "true" : "false");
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
    printf("    \"cleared_via_production_victory_triggers\": true,\n");
    printf("    \"adversarial_mandatory_chapters_cleared\": %d,\n", sAdversarialMandatoryChapters);
    printf("    \"blocked_objective_negative_controls_passed\": %d,\n", sAdversarialBlockedNegControls);
    printf("    \"adversarial_ending_cards_rendered\": %d,\n", sAdversarialEndingCards);
    printf("    \"three_difficulty_monotonic\": %s\n", sDifficultyMonotonicOk ? "true" : "false");
    printf("  },\n");
    printf("  \"ai_switch\": {\n");
    printf("    \"transitions_verified\": %d\n", sAiTransitionsVerified);
    printf("  },\n");
    printf("  \"map_changes\": {\n");
    printf("    \"production_apply_map_changes_linked\": true,\n");
    printf("    \"chapters_checked\": %d,\n", sMapChangeChaptersChecked);
    printf("    \"entries_verified\": %d,\n", sMapChangeEntriesVerified);
    printf("    \"nonzero_tiles_applied\": %d,\n", sMapChangeNonZeroTilesApplied);
    printf("    \"zero_tiles_preserved\": %d,\n", sMapChangeZeroTilesPreserved);
    printf("    \"all_zero_tile_array_rejected\": %s,\n", sMapChangeAllZeroRejected ? "true" : "false");
    printf("    \"negative_controls_passed\": %d\n", sMapChangeNegControls);
    printf("  }\n");
    printf("}\n");
    return 0;
}
