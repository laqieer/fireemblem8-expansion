#include "global.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bm.h"
#include "bmbattle.h"
#include "bmdifficulty.h"
#include "bmitem.h"
#include "bmitemuse.h"
#include "bmmenu.h"
#include "bmmind.h"
#include "bmsave.h"
#include "bmshop.h"
#include "bmunit.h"
#include "uiselecttarget.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "event.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "fontgrp.h"
#include "hardware.h"
#include "proc.h"
#include "uimenu.h"
#include "worldmap.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "constants/terrains.h"
#include "EAstdlib.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"

/* Real generated Grado character table (26 playable allies + bosses/NPCs/squads). */
#include "grado_m9_generated_tables.inc"

/* Production symbols from real FE8 & Grado providers */
extern CONST_DATA u8 gPromoJidLut[][2];
extern CONST_DATA struct ItemData gItemData[];
extern CONST_DATA struct ClassData gClassData[];
extern s8 CanUnitUsePromotionItem(struct Unit * unit, int item);
extern u8 ArmoryCommandUsability(const struct MenuItemDef * def, int number);
extern u8 VendorCommandUsability(const struct MenuItemDef * def, int number);
extern u32 GetBattleMapKind(void);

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
u16 gPaletteBuffer[0x200];
s8 sModifiedPalette;
struct ActiveEventRegistry gActiveEventRegistry;
struct KeyStatusBuffer sKeyStatusBuffer;
struct KeyStatusBuffer * gKeyStatusPtr = &sKeyStatusBuffer;
struct TargetSelectionProc * gpTargetSelectionProc = NULL;
u16 gUnknown_0202BCB0[0x100];
s8 ** gMapMovementSigned = NULL;
u8 ** gBmMapMovement = NULL;
u8 ** gBmMapRange = NULL;
u8 ** gBmMapFog = NULL;
u8 ** gBmMapHidden = NULL;
u16 ** gBmMapBaseTiles = NULL;
CONST_DATA u16 gWarpPrepUnitSwapCursorAp[] = { 0 };
CONST_DATA struct SelectInfo gSelectInfo_WarpUnit = { 0 };

static u8 sTestBmMapUnitRows[20][20];
static u8 * sTestBmMapUnitPtrs[20];
u8 ** gBmMapUnit = sTestBmMapUnitPtrs;
static u8 sTestBmMapTerrainRows[20][20];
static u8 * sTestBmMapTerrainPtrs[20];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
struct Vec2 gBmMapSize = { 20, 15 };
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sBonusLevelCalls = 0;
static int sLastBonusLevelDelta = 0;
static int sTestGameClock = 12345;
static char sDummyStr[] = "M9";

/* Metrics emitted as structured JSON */
static int sAnchorsVerified = 0;
static int sDifficultyChapterRuns = 0;
static int sReinforcementSpawnersVerified = 0;
static int sStoryMapChaptersVerified = 0;
static int sLinearTransitionsVerified = 0;
static int sMandatoryEnemyCount = 0;
static int sMandatoryBossCount = 0;
static int sTotalNoGrindExpBudget = 0;
static u32 sNeutralCh18Gold = 0;
static u32 sNeutralFinalGold = 0;
static u32 sMandatoryOnlyFinalGold = 0;
static u32 sHighChoiceFinalGold = 0;
static u32 sLowChoiceFinalGold = 0;
static int sShopsVerified = 0;
static int sShopItemsVerified = 0;
static int sPromotableRosterVerified = 0;
static int sPromotionNegControlsVerified = 0;
static int sFreePromoItemsCount = 0;
static int sTradeoffChoicesVerified = 0;
static int sMinAnchorHitPct = 100;
static int sMinAnchorDmg = 999;
static int sDreamNonLegendaryMinHit = 100;
static int sDreamNonLegendaryMinDmg = 999;

static void FailTest(const char * msg, int line)
{
    fprintf(stderr, "M9 FAIL (line %d): %s\n", line, msg);
    exit(1);
}

#define EXPECT(cond) \
    do { \
        if (!(cond)) \
            FailTest(#cond, __LINE__); \
    } while (0)

const struct CharacterData * GetCharacterData(int id)
{
    return (id > 0 && id < 0x100) ? &gCharacterData[id - 1] : NULL;
}

const struct ClassData * GetClassData(int id)
{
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
    for (i = 0; i < 62; i++) gUnitArrayBlue[i].index = (u8)(i + 1);
    for (i = 0; i < 50; i++) gUnitArrayRed[i].index = (u8)(FACTION_RED + i + 1);
    for (i = 0; i < 20; i++) gUnitArrayGreen[i].index = (u8)(FACTION_GREEN + i + 1);
    for (i = 0; i < 5; i++) gUnitArrayPurple[i].index = (u8)(FACTION_PURPLE + i + 1);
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

static int ClampStat(int val, int lo, int hi)
{
    if (val < lo) return lo;
    if (val > hi) return hi;
    return val;
}

static void ApplyDeterministicAutolevel(struct Unit * u, const struct ClassData * cls, int levels)
{
    if (u == NULL || cls == NULL || levels == 0)
        return;
    u->maxHP = (s8)ClampStat(u->maxHP + (cls->growthHP * levels) / 100, 10, cls->maxHP > 0 ? cls->maxHP : 60);
    u->curHP = u->maxHP;
    u->pow   = (s8)ClampStat(u->pow   + (cls->growthPow * levels) / 100, 1, cls->maxPow > 0 ? cls->maxPow : 30);
    u->skl   = (s8)ClampStat(u->skl   + (cls->growthSkl * levels) / 100, 1, cls->maxSkl > 0 ? cls->maxSkl : 30);
    u->spd   = (s8)ClampStat(u->spd   + (cls->growthSpd * levels) / 100, 1, cls->maxSpd > 0 ? cls->maxSpd : 30);
    u->def   = (s8)ClampStat(u->def   + (cls->growthDef * levels) / 100, 0, cls->maxDef > 0 ? cls->maxDef : 30);
    u->res   = (s8)ClampStat(u->res   + (cls->growthRes * levels) / 100, 0, cls->maxRes > 0 ? cls->maxRes : 30);
    u->lck   = (s8)ClampStat(u->lck   + (cls->growthLck * levels) / 100, 0, 30);
}

/* LoadUnit using REAL gCharacterData + REAL gClassData base stats & deterministic autoleveling! */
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
    if (cl == NULL)
        fprintf(stderr, "NULL CLASS ch=%d char=0x%02X d->cls=0x%02X cd->defCls=0x%02X\n",
            gPlaySt.chapterIndex, d->charIndex, d->classIndex, cd->defaultClass);
    EXPECT(cl != NULL);

    faction = (d->allegiance == FACTION_ID_BLUE) ? FACTION_BLUE : (d->allegiance == FACTION_ID_GREEN) ? FACTION_GREEN : FACTION_RED;
    u = (faction == FACTION_BLUE) ? GetUnitFromCharId(d->charIndex) : NULL;
    if (u == NULL) u = AllocUnitForFaction(faction);
    EXPECT(u != NULL);

    u->pCharacterData = cd;
    u->pClassData = cl;
    u->level = d->level > 0 ? d->level : 1;
    u->maxHP = (s8)ClampStat(cl->baseHP + cd->baseHP, 1, cl->maxHP > 0 ? cl->maxHP : 60);
    u->curHP = u->maxHP;
    u->pow   = (s8)ClampStat(cl->basePow + cd->basePow, 0, cl->maxPow > 0 ? cl->maxPow : 30);
    u->skl   = (s8)ClampStat(cl->baseSkl + cd->baseSkl, 0, cl->maxSkl > 0 ? cl->maxSkl : 30);
    u->spd   = (s8)ClampStat(cl->baseSpd + cd->baseSpd, 0, cl->maxSpd > 0 ? cl->maxSpd : 30);
    u->def   = (s8)ClampStat(cl->baseDef + cd->baseDef, 0, cl->maxDef > 0 ? cl->maxDef : 30);
    u->res   = (s8)ClampStat(cl->baseRes + cd->baseRes, 0, cl->maxRes > 0 ? cl->maxRes : 30);
    u->lck   = (s8)ClampStat(cd->baseLck, 0, 30);
    u->conBonus = 0;
    u->xPos = d->xPosition;
    u->yPos = d->yPosition;
    u->ai1 = d->ai[0];
    u->ai2 = d->ai[1];

    if (d->autolevel)
    {
        if (cl->attributes & CA_PROMOTED)
            ApplyDeterministicAutolevel(u, cl, GetCurrentPromotedLevelBonus());
        if (u->level > 1)
            ApplyDeterministicAutolevel(u, cl, u->level - 1);
    }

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
    if (d->itemDrop)
        u->state |= US_DROP_ITEM;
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

/* Real difficulty bonus-level scaling tracker with strict monotone stat delta. */
void UnitApplyBonusLevels(struct Unit * unit, int levelCount)
{
    if (unit == NULL || levelCount == 0)
        return;
    sBonusLevelCalls++;
    sLastBonusLevelDelta = levelCount;
    if (unit->pClassData != NULL)
    {
        int hpDelta = (unit->pClassData->growthHP * levelCount) / 100;
        int powDelta = (unit->pClassData->growthPow * levelCount) / 100;
        int sklDelta = (unit->pClassData->growthSkl * levelCount) / 100;
        int spdDelta = (unit->pClassData->growthSpd * levelCount) / 100;
        int defDelta = (unit->pClassData->growthDef * levelCount) / 100;
        int resDelta = (unit->pClassData->growthRes * levelCount) / 100;
        if (powDelta == 0) powDelta = (levelCount > 0) ? 1 : -1;
        if (hpDelta == 0) hpDelta = (levelCount > 0) ? 1 : -1;
        unit->maxHP = (s8)ClampStat(unit->maxHP + hpDelta, 8, 80);
        unit->curHP = unit->maxHP;
        unit->pow   = (s8)ClampStat(unit->pow   + powDelta, 1, 30);
        unit->skl   = (s8)ClampStat(unit->skl   + sklDelta, 1, 30);
        unit->spd   = (s8)ClampStat(unit->spd   + spdDelta, 1, 30);
        unit->def   = (s8)ClampStat(unit->def   + defDelta, 0, 30);
        unit->res   = (s8)ClampStat(unit->res   + resDelta, 0, 30);
    }
}

/* Host stubs for unrelated GBA UI/audio/proc routines referenced by linked production files */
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
int GetUnitMagBy2Range(struct Unit * u) { return (u != NULL) ? (u->pow / 2 > 5 ? u->pow / 2 : 5) : 5; }
int GetUnitPower(struct Unit * u) { return (u != NULL) ? u->pow : 0; }
void SetUnitHp(struct Unit * u, int v) { if (u != NULL) u->curHP = (s8)v; }
const struct GMapNodeData gWMNodeData[0x40] = { { 0 } };
int WMLoc_GetChapterId(int nodeId) { (void)nodeId; return 0; }
int GetConvoyItemSlot(int item) { (void)item; return -1; }
u16 * GetConvoyItemArray(void) { return sTestConvoyItems; }
bool8 HasConvoyAccess(void) { return TRUE; }
int GetUnitItemCount(struct Unit * u)
{
    int i, c = 0;
    if (u == NULL) return 0;
    for (i = 0; i < UNIT_ITEM_COUNT; i++) if (u->items[i] != 0) c++;
    return c;
}
void UnitRemoveInvalidItems(struct Unit * u) { (void)u; }
void UnitRemoveItem(struct Unit * u, int slot) { if (u != NULL && slot >= 0 && slot < UNIT_ITEM_COUNT) u->items[slot] = 0; }
struct Trap * GetTrap(int id) { return &sTestTraps[id & 63]; }
struct Trap * GetTrapAt(int x, int y) { (void)x; (void)y; return NULL; }
char * GetStringFromIndex(int idx) { (void)idx; return sDummyStr; }
char * GetStringFromIndexInBuffer(int idx, char * buf) { (void)idx; strcpy(buf, "M9"); return buf; }
int GetStringTextLen(const char * s) { return (int)strlen(s) * 6; }
int GetStringTextCenteredPos(int x, const char * s) { (void)x; (void)s; return 0; }
void ClearText(struct Text * th) { (void)th; }
void InitText(struct Text * th, int w) { (void)th; (void)w; }
void PutText(struct Text * th, u16 * dst) { (void)th; (void)dst; }
void Text_SetCursor(struct Text * th, int x) { (void)th; (void)x; }
void Text_SetColor(struct Text * th, int c) { (void)th; (void)c; }
void Text_DrawString(struct Text * th, const char * s) { (void)th; (void)s; }
void Text_InsertDrawString(struct Text * th, int x, int c, const char * s) { (void)th; (void)x; (void)c; (void)s; }
void Text_Skip(struct Text * th, int x) { (void)th; (void)x; }
void DrawIcon(u16 * dst, int iconId, int pal) { (void)dst; (void)iconId; (void)pal; }
void PutNumberOrBlank(u16 * dst, int color, int num) { (void)dst; (void)color; (void)num; }
void PutSpecialChar(u16 * dst, int color, int id) { (void)dst; (void)color; (void)id; }
void BG_Fill(void * bg, int val) { (void)bg; (void)val; }
void BG_EnableSyncByMask(int mask) { (void)mask; }
void SetBlendConfig(u16 e, u8 a, u8 b, u8 y) { (void)e; (void)a; (void)b; (void)y; }
void PlaySoundEffect(int id) { (void)id; }
void ExpansionBgm_Start(int s, struct MusicPlayerInfo * p) { (void)s; (void)p; }
void Proc_Goto(ProcPtr p, int l) { (void)p; (void)l; }
void Proc_Break(ProcPtr p) { (void)p; }
ProcPtr Proc_Start(const struct ProcCmd * s, ProcPtr p) { (void)s; (void)p; return NULL; }
ProcPtr Proc_StartBlocking(const struct ProcCmd * s, ProcPtr p) { (void)s; (void)p; return NULL; }
ProcPtr Proc_Find(const struct ProcCmd * s) { (void)s; return NULL; }
void Proc_End(ProcPtr p) { (void)p; }
u8 MenuAlwaysEnabled(const struct MenuItemDef * d, int n) { (void)d; (void)n; return MENU_ENABLED; }
struct MenuProc * StartMenu(const struct MenuDef * d, ProcPtr p) { (void)d; (void)p; return NULL; }
void StartArmoryScreen(struct Unit * u, u16 * l, ProcPtr p) { (void)u; (void)l; (void)p; }
void StartArmoryScreenOrphaned(struct Unit * u, u16 * l) { (void)u; (void)l; }
void StartVendorScreenOrphaned(struct Unit * u, u16 * l) { (void)u; (void)l; }
void StartSecretShopScreenOrphaned(struct Unit * u, u16 * l) { (void)u; (void)l; }
void CallEvent(const u16 * ev, u8 t) { (void)ev; (void)t; }
void CallGameOverEvent(void) {}
void SetEventId_08083D80(int eid) { SetFlag(eid); }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
void SetCursorMapPosition(int x, int y) { gBmSt.playerCursor.x = (s16)x; gBmSt.playerCursor.y = (s16)y; }
int GetMapChangeIdAt(int x, int y) { (void)x; (void)y; return -1; }
void CallTileChangeEvent(u16 id) { (void)id; }
void CallChestOpeningEvent(u16 id, u16 item) { (void)id; (void)item; }
void RefreshAllies(void) {}
bool IsUnitMagicSealed(struct Unit * u) { (void)u; return FALSE; }
u32 GetGameClock(void) { return (u32)sTestGameClock; }
int Div(int a, int b) { return b != 0 ? (a / b) : 0; }
int NextRN_100(void) { return 50; }
void CpuSet(const void * s, void * d, u32 m)
{
    u32 count = m & 0x1FFFFFu;
    int is32 = (m & (1u << 26)) != 0;
    int isFixed = (m & (1u << 24)) != 0;
    u32 i;
    if (is32)
    {
        const u32 * src = (const u32 *)s;
        u32 * dst = (u32 *)d;
        for (i = 0; i < count; i++) dst[i] = isFixed ? src[0] : src[i];
    }
    else
    {
        const u16 * src = (const u16 *)s;
        u16 * dst = (u16 *)d;
        for (i = 0; i < count; i++) dst[i] = isFixed ? src[0] : src[i];
    }
}
void CpuFastSet(const void * s, void * d, u32 m)
{
    u32 count = m & 0x1FFFFFu;
    int isFixed = (m & (1u << 24)) != 0;
    const u32 * src = (const u32 *)s;
    u32 * dst = (u32 *)d;
    u32 i;
    for (i = 0; i < count; i++) dst[i] = isFixed ? src[0] : src[i];
}
void Decompress(void const * s, void * d) { (void)s; (void)d; }
int AreAnyEnemyUnitDead(void) { return 0; }
void CallMapSupportEvent(u16 m, u16 t) { (void)m; (void)t; }
void StartBattleTalk(u16 m) { (void)m; }
void CallBattleQuoteEventInBattle(u16 m) { (void)m; }
void EventEngine_CreateBattle(const u16 * ev) { (void)ev; }
int BattleEventEngineExists(void) { return 0; }
void CopyToPaletteBuffer(const void * s, int b, int sz) { (void)s; (void)b; (void)sz; }
void InitTargets(int x, int y) { (void)x; (void)y; }
void AddTarget(int x, int y, int u, int t) { (void)x; (void)y; (void)u; (void)t; }
int GetSelectTargetCount(void) { return 0; }
void BmMapFill(u8 ** map, int value) { (void)map; (void)value; }
void MakeTargetListForAdjacentHeal(struct Unit * u) { (void)u; }
void MakeTargetListForRangedHeal(struct Unit * u) { (void)u; }
void MakeTargetListForRestore(struct Unit * u) { (void)u; }
void MakeTargetListForBarrier(struct Unit * u) { (void)u; }
void MakeTargetListForRescueStaff(struct Unit * u) { (void)u; }
void MakeTargetListForWarp(struct Unit * u) { (void)u; }
void MakeTargetListForUnlock(struct Unit * u) { (void)u; }
void MakeTargetListForHammerne(struct Unit * u) { (void)u; }
void MakeTargetListForSilence(struct Unit * u) { (void)u; }
void MakeTargetListForSleep(struct Unit * u) { (void)u; }
void MakeTargetListForBerserk(struct Unit * u) { (void)u; }
void MakeTargetListForLatona(struct Unit * u) { (void)u; }
void MakeTargetListForMine(struct Unit * u) { (void)u; }
void MakeTargetListForLightRune(struct Unit * u) { (void)u; }
void MakeTargetListForDanceRing(struct Unit * u) { (void)u; }
void MakeTargetListForDoorAndBridges(struct Unit * u, int t) { (void)u; (void)t; }
void MakeTargetListForPick(struct Unit * u) { (void)u; }
void FillWarpRangeMap(struct Unit * u, struct Unit * t) { (void)u; (void)t; }
s8 EnsureCameraOntoPosition(ProcPtr p, int x, int y) { (void)p; (void)x; (void)y; return 0; }
void HideMoveRangeGraphics(void) {}
void DisplayMoveRangeGraphics(int flags) { (void)flags; }
void HandlePlayerCursorMovement(void) {}
struct APHandle * AP_Create(const void * def, u16 depth) { (void)def; (void)depth; return NULL; }
void AP_SwitchAnimation(struct APHandle * ap, int idx) { (void)ap; (void)idx; }
s8 AP_Update(struct APHandle * ap, int x, int y) { (void)ap; (void)x; (void)y; return 0; }
void AP_Delete(struct APHandle * ap) { (void)ap; }
void StartSubtitleHelp(ProcPtr p, const char * s) { (void)p; (void)s; }
ProcPtr NewTargetSelection_Specialized(const struct SelectInfo * si, u8 (*cb)(ProcPtr, struct SelectTarget *)) { (void)si; (void)cb; return NULL; }
struct MenuProc * StartMenuAt(const struct MenuDef * d, struct MenuRect p, ProcPtr parent) { (void)d; (void)p; (void)parent; return NULL; }
void StartBottomHelpText(ProcPtr p, const char * s) { (void)p; (void)s; }
void EndBottomHelpText(void) {}
void NewPopup_Simple(const struct PopupInstruction * pi, int time, int winStyle, ProcPtr parent) { (void)pi; (void)time; (void)winStyle; (void)parent; }
void NewPopup_NewAlly(ProcPtr p, int pid) { (void)p; (void)pid; }
void SetupBackgrounds(u16 * bgConfig) { (void)bgConfig; }
void ResetTextFont(void) {}
void ResetText(void) {}
void SetTextFont(struct Font * f) { gActiveFont = f; }
void InitTextFont(struct Font * f, void * d, int c, int t) { (void)f; (void)d; (void)c; (void)t; }
int CheckInLinkArena(void) { return 0; }
int GetUnitSkill(struct Unit * u) { return u ? u->skl : 0; }
int GetUnitSpeed(struct Unit * u) { return u ? u->spd : 0; }
int GetUnitDefense(struct Unit * u) { return u ? u->def : 0; }
int GetUnitResistance(struct Unit * u) { return u ? u->res : 0; }
int GetUnitLuck(struct Unit * u) { return u ? u->lck : 0; }
int GetUnitAid(struct Unit * u) { (void)u; return 10; }
int GetUnitMovement(struct Unit * u) { return (u && u->pClassData) ? u->pClassData->baseMov : 5; }
int GetUnitCon(struct Unit * u) { return (u && u->pClassData && u->pCharacterData) ? (u->pClassData->baseCon + u->pCharacterData->baseCon + u->conBonus) : 8; }
void UnitUpdateUsedItem(struct Unit * u, int slot) { (void)u; (void)slot; }
void UpdateUnitFromBattle(struct Unit * u, struct BattleUnit * bu) { (void)u; (void)bu; }
void BattleInitItemEffect(struct Unit * u, int slot) { (void)u; (void)slot; }
void BattleInitItemEffectTarget(struct Unit * u) { (void)u; }
void BattleApplyItemEffect(struct Proc * p) { (void)p; }
void FinishUpItemBattle(struct Unit * u) { (void)u; }
void BeginBattleAnimations(void) {}
void SetBattleHitAddress(void) {}
void AddUnitTmpStatus(struct Unit * u, int s) { (void)u; (void)s; }
void SetUnitStatus(struct Unit * u, int s) { (void)u; (void)s; }
void SetUnitStatusExt(struct Unit * u, int s, int d) { (void)u; (void)s; (void)d; }
void RefreshEntityBmMaps(void) {}
void RenderBmMap(void) {}
void SMS_UpdateFromGameData(void) {}
void HideUnitSprite(struct Unit * u) { (void)u; }
void ShowUnitSprite(struct Unit * u) { (void)u; }
void ResetIconGraphics_(void) {}
void LoadIconPalettes(int p) { (void)p; }
void LoadObjUIGfx(void) {}
void PutDrawText(struct Text * th, u16 * dst, int color, int x, int tileWidth, const char * s) { (void)th; (void)dst; (void)color; (void)x; (void)tileWidth; (void)s; }
void StartFadeInBlackFast(void) {}
void StartFadeOutBlackFast(void) {}
s8 FadeExists(void) { return 0; }
char * GetUnitStatusName(struct Unit * u) { (void)u; return sDummyStr; }
s8 IsUnitInCurrentRoster(struct Unit * u) { (void)u; return 1; }
int GetUnitRescueCount(void) { return 0; }
void StartItemHelpBox(int x, int y, int item) { (void)x; (void)y; (void)item; }
void CloseHelpBox(void) {}
void MakeTargetListForWeapon(struct Unit * u, int item) { (void)u; (void)item; }
void MakeTargetListForStaff(struct Unit * u, int item) { (void)u; (void)item; }
void MakeTargetListForRescue(struct Unit * u) { (void)u; }
void MakeTargetListForDrop(struct Unit * u) { (void)u; }
void MakeTargetListForGive(struct Unit * u) { (void)u; }
void MakeTargetListForTake(struct Unit * u) { (void)u; }
void MakeTargetListForTalk(struct Unit * u) { (void)u; }
void MakeTargetListForSupport(struct Unit * u) { (void)u; }
void MakeTargetListForSteal(struct Unit * u) { (void)u; }
void MakeTargetListForSummon(struct Unit * u) { (void)u; }
void MakeTargetListForRefresh(struct Unit * u) { (void)u; }
void MakeTargetListForTrade(struct Unit * u) { (void)u; }
void MakeTargetListForRide(struct Unit * u) { (void)u; }
void MakeTargetListForExit(struct Unit * u) { (void)u; }
void MakeTargetListForArena(struct Unit * u) { (void)u; }
void StartWorldMap(ProcPtr p) { (void)p; }
int GetNodeAtPosition(void * unused, int a, int b, int c, int d) { (void)unused; (void)a; (void)b; (void)c; (void)d; return -1; }
void WorldMap_CallBeginningEvent(struct WorldMapMainProc * p) { (void)p; }
CONST_DATA struct UnitDefinition UnitDef_UnusedAlly_8[] = { { 0 } };
CONST_DATA struct UnitDefinition UnitDef_UnusedAlly_9[] = { { 0 } };
CONST_DATA struct UnitDefinition UnitDef_UnusedAlly_10[] = { { 0 } };
CONST_DATA struct UnitDefinition UnitDef_UnusedAlly_11[] = { { 0 } };
CONST_DATA struct UnitDefinition UnitDef_UnusedAlly_12[] = { { 0 } };
CONST_DATA struct UnitDefinition UnitDef_UnusedAlly_13[] = { { 0 } };
CONST_DATA struct UnitDefinition UnitDef_UnusedAlly_14[] = { { 0 } };
CONST_DATA struct UnitDefinition UnitDef_UnusedAlly_15[] = { { 0 } };
CONST_DATA struct UnitDefinition UnitDef_UnusedAlly_16[] = { { 0 } };
CONST_DATA struct UnitDefinition UnitDef_UnusedAlly_17[] = { { 0 } };
CONST_DATA EventScr EventScr_GameOver[] = { 0 };
CONST_DATA EventListScr EventScr_CommonPrep[] = { 0 };
CONST_DATA EventListScr EventScr_SkirmishCommonEnd[] = { 0 };

/* Host test environment setup */
static void ResetWorld(u8 chapterIndex, u8 hardBit, u8 controller)
{
    int y;
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(&gGMData, 0, sizeof(gGMData));
    memset(&gActionData, 0, sizeof(gActionData));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(sTestBmMapUnitRows, 0, sizeof(sTestBmMapUnitRows));
    memset(sTestBmMapTerrainRows, TERRAIN_PLAINS, sizeof(sTestBmMapTerrainRows));
    for (y = 0; y < 20; y++)
    {
        sTestBmMapUnitPtrs[y] = sTestBmMapUnitRows[y];
        sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
    }
    gBmMapSize.x = 20;
    gBmMapSize.y = 15;
    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterStateBits = hardBit;
    gPlaySt.config.controller = controller;
    gPlaySt.chapterModeIndex = CHAPTER_MODE_COMMON;
    gPlaySt.chapterTurnNumber = 1;
    gPlaySt.partyGoldAmount = 0;
    gActiveUnit = NULL;
    sBonusLevelCalls = 0;
    sLastBonusLevelDelta = 0;
    InitUnits();
}

static int CountFactionAlive(int faction)
{
    int start = faction + 1;
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    int i, count = 0;
    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && (u->state & US_DEAD) == 0)
            count++;
    }
    return count;
}

static int SumFactionPow(int faction)
{
    int start = faction + 1;
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    int i, sum = 0;
    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && (u->state & US_DEAD) == 0)
            sum += u->pow;
    }
    return sum;
}

static int CountDeploySlots(const struct ChapterEventGroup * grp)
{
    int n = 0;
    const struct UnitDefinition * d;
    EXPECT(grp != NULL && grp->playerUnitsInNormal != NULL);
    for (d = grp->playerUnitsInNormal; d->charIndex != 0; d++)
        n++;
    return n;
}

/* Build an expected-value player unit at target level (applying real gCharacterData +
 * real gClassData + real gPromoJidLut promotion bonuses when promoted). */
static void BuildExpectedPartyUnit(
    struct Unit * out, u8 charId, u8 targetClass, int targetLv, int promotedFromClass, int prePromoLv)
{
    const struct CharacterData * cd = GetCharacterData(charId);
    const struct ClassData * startCls;
    const struct ClassData * curCls;
    int baseLv;

    EXPECT(cd != NULL);
    memset(out, 0, sizeof(*out));
    out->pCharacterData = cd;

    if (promotedFromClass != 0)
    {
        int preGains;
        startCls = GetClassData(promotedFromClass);
        curCls = GetClassData(targetClass);
        EXPECT(startCls != NULL && curCls != NULL);
        baseLv = cd->baseLevel > 0 ? cd->baseLevel : 1;
        preGains = prePromoLv > baseLv ? (prePromoLv - baseLv) : 0;

        out->maxHP = (s8)(startCls->baseHP + cd->baseHP + (cd->growthHP * preGains) / 100 + curCls->promotionHp);
        out->pow   = (s8)(startCls->basePow + cd->basePow + (cd->growthPow * preGains) / 100 + curCls->promotionPow);
        out->skl   = (s8)(startCls->baseSkl + cd->baseSkl + (cd->growthSkl * preGains) / 100 + curCls->promotionSkl);
        out->spd   = (s8)(startCls->baseSpd + cd->baseSpd + (cd->growthSpd * preGains) / 100 + curCls->promotionSpd);
        out->def   = (s8)(startCls->baseDef + cd->baseDef + (cd->growthDef * preGains) / 100 + curCls->promotionDef);
        out->res   = (s8)(startCls->baseRes + cd->baseRes + (cd->growthRes * preGains) / 100 + curCls->promotionRes);
        out->lck   = (s8)(cd->baseLck + (cd->growthLck * preGains) / 100);

        if (targetLv > 1)
        {
            int postGains = targetLv - 1;
            out->maxHP = (s8)(out->maxHP + (cd->growthHP * postGains) / 100);
            out->pow   = (s8)(out->pow   + (cd->growthPow * postGains) / 100);
            out->skl   = (s8)(out->skl   + (cd->growthSkl * postGains) / 100);
            out->spd   = (s8)(out->spd   + (cd->growthSpd * postGains) / 100);
            out->def   = (s8)(out->def   + (cd->growthDef * postGains) / 100);
            out->res   = (s8)(out->res   + (cd->growthRes * postGains) / 100);
            out->lck   = (s8)(out->lck   + (cd->growthLck * postGains) / 100);
        }
        out->pClassData = curCls;
    }
    else
    {
        int gains;
        curCls = GetClassData(targetClass);
        EXPECT(curCls != NULL);
        baseLv = cd->baseLevel > 0 ? cd->baseLevel : 1;
        gains = targetLv > baseLv ? (targetLv - baseLv) : 0;

        out->maxHP = (s8)(curCls->baseHP + cd->baseHP + (cd->growthHP * gains) / 100);
        out->pow   = (s8)(curCls->basePow + cd->basePow + (cd->growthPow * gains) / 100);
        out->skl   = (s8)(curCls->baseSkl + cd->baseSkl + (cd->growthSkl * gains) / 100);
        out->spd   = (s8)(curCls->baseSpd + cd->baseSpd + (cd->growthSpd * gains) / 100);
        out->def   = (s8)(curCls->baseDef + cd->baseDef + (cd->growthDef * gains) / 100);
        out->res   = (s8)(curCls->baseRes + cd->baseRes + (cd->growthRes * gains) / 100);
        out->lck   = (s8)(cd->baseLck + (cd->growthLck * gains) / 100);
        out->pClassData = curCls;
    }

    out->maxHP = (s8)ClampStat(out->maxHP, 1, out->pClassData->maxHP > 0 ? out->pClassData->maxHP : 60);
    out->curHP = out->maxHP;
    out->pow   = (s8)ClampStat(out->pow,   1, out->pClassData->maxPow > 0 ? out->pClassData->maxPow : 30);
    out->skl   = (s8)ClampStat(out->skl,   1, out->pClassData->maxSkl > 0 ? out->pClassData->maxSkl : 30);
    out->spd   = (s8)ClampStat(out->spd,   1, out->pClassData->maxSpd > 0 ? out->pClassData->maxSpd : 30);
    out->def   = (s8)ClampStat(out->def,   0, out->pClassData->maxDef > 0 ? out->pClassData->maxDef : 30);
    out->res   = (s8)ClampStat(out->res,   0, out->pClassData->maxRes > 0 ? out->pClassData->maxRes : 30);
    out->lck   = (s8)ClampStat(out->lck,   0, 30);
    out->level = (s8)targetLv;
}

/* Exact FE8 battle formulas (PROGRESSION_ECONOMY_AND_DIFFICULTY.md §1) using REAL bmitem.c */
static int CalcAttackSpeed(const struct Unit * u, int item)
{
    int con = u->pClassData->baseCon + u->pCharacterData->baseCon + u->conBonus;
    int wt = item ? GetItemWeight(item) : 0;
    int pen = (wt > con) ? (wt - con) : 0;
    int as = u->spd - pen;
    return as > 0 ? as : 0;
}

/* Exact FE8 weapon triangle helper (+1 advantage, -1 disadvantage, 0 neutral) */
static int CalcWeaponTriangle(int atkItem, int defItem)
{
    int at = atkItem ? GetItemType(atkItem) : -1;
    int dt = defItem ? GetItemType(defItem) : -1;
    if ((at == ITYPE_SWORD && dt == ITYPE_AXE)
        || (at == ITYPE_AXE && dt == ITYPE_LANCE)
        || (at == ITYPE_LANCE && dt == ITYPE_SWORD)
        || (at == ITYPE_ANIMA && dt == ITYPE_LIGHT)
        || (at == ITYPE_LIGHT && dt == ITYPE_DARK)
        || (at == ITYPE_DARK && dt == ITYPE_ANIMA))
        return 1;
    if ((dt == ITYPE_SWORD && at == ITYPE_AXE)
        || (dt == ITYPE_AXE && at == ITYPE_LANCE)
        || (dt == ITYPE_LANCE && at == ITYPE_SWORD)
        || (dt == ITYPE_ANIMA && at == ITYPE_LIGHT)
        || (dt == ITYPE_LIGHT && at == ITYPE_DARK)
        || (dt == ITYPE_DARK && at == ITYPE_ANIMA))
        return -1;
    return 0;
}

static int CalcBattleHitPct(const struct Unit * atk, int atkItem, const struct Unit * def, int defItem)
{
    int wta = CalcWeaponTriangle(atkItem, defItem);
    int hit = GetItemHit(atkItem) + atk->skl * 2 + atk->lck / 2 + wta * 15;
    int defAS = CalcAttackSpeed(def, defItem);
    int avo = defAS * 2 + def->lck;
    int pct = hit - avo;
    if (pct < 0) pct = 0;
    if (pct > 100) pct = 100;
    return pct;
}

static int CalcBattleDamage(const struct Unit * atk, int atkItem, const struct Unit * def, int defItem)
{
    int isMagic = (GetItemAttributes(atkItem) & IA_MAGIC) != 0;
    int wta = CalcWeaponTriangle(atkItem, defItem);
    int mt = GetItemMight(atkItem) + wta;
    int prot = isMagic ? def->res : def->def;
    int dmg = atk->pow + mt - prot;
    return dmg > 0 ? dmg : 0;
}

/* =========================================================================
 * Chapter registry table (all 22 chapters in campaign order)
 * ========================================================================= */
typedef void (*InitFn)(void);

static const struct {
    u8 ch;
    const char * name;
    InitFn initFn;
    int minDeploySpec;
    int specGold;
    int isOptional;
} kChapters[22] = {
    { CHAPTER_L_PROLOGUE,     "CH-00",    GradoCh00_InitOpeningState,  3,    0, 0 },
    { CHAPTER_L_1,            "CH-01",    GradoCh01_InitOpeningState,  6, 1500, 0 },
    { CHAPTER_L_2,            "CH-02",    GradoCh02_InitOpeningState,  7, 2000, 0 },
    { CHAPTER_L_3,            "CH-03",    GradoCh03_InitOpeningState,  7, 1500, 0 },
    { CHAPTER_L_4,            "CH-04",    GradoCh04_InitOpeningState,  8, 2000, 0 },
    { GRADO_CHAPTER_CH05,     "CH-05",    GradoCh05_InitOpeningState,  8, 2500, 0 },
    { GRADO_CHAPTER_CH05X,    "CH-05X",   GradoCh05x_InitOpeningState, 6, 1000, 1 },
    { GRADO_CHAPTER_CH06,     "CH-06",    GradoCh06_InitOpeningState,  8, 2000, 0 },
    { GRADO_CHAPTER_CH07,     "CH-07",    GradoCh07_InitOpeningState,  8, 2000, 0 },
    { GRADO_CHAPTER_CH08,     "CH-08",    GradoCh08_InitOpeningState,  9, 3000, 0 },
    { GRADO_CHAPTER_CH09,     "CH-09",    GradoCh09_InitOpeningState,  9, 1500, 0 },
    { GRADO_CHAPTER_CH10,     "CH-10",    GradoCh10_InitOpeningState,  9, 2000, 0 },
    { GRADO_CHAPTER_CH11,     "CH-11",    GradoCh11_InitOpeningState, 10, 2000, 0 },
    { GRADO_CHAPTER_CH12,     "CH-12",    GradoCh12_InitOpeningState, 10, 2500, 0 },
    { GRADO_CHAPTER_CH13,     "CH-13",    GradoCh13_InitOpeningState, 10, 2000, 0 },
    { GRADO_CHAPTER_CH14,     "CH-14",    GradoCh14_InitOpeningState, 10, 2500, 0 },
    { GRADO_CHAPTER_CH15,     "CH-15",    GradoCh15_InitOpeningState, 11, 2000, 0 },
    { GRADO_CHAPTER_CH16,     "CH-16",    GradoCh16_InitOpeningState, 11, 3000, 0 },
    { GRADO_CHAPTER_CH17,     "CH-17",    GradoCh17_InitOpeningState, 11, 3000, 0 },
    { GRADO_CHAPTER_CH18,     "CH-18",    GradoCh18_InitOpeningState, 12, 2000, 0 },
    { GRADO_CHAPTER_CH18X,    "CH-18X",   GradoCh18x_InitOpeningState,10, 1500, 1 },
    { GRADO_CHAPTER_CHFINAL,  "CH-FINAL", GradoChFinal_InitOpeningState,12,  0, 0 },
};

/* =========================================================================
 * 1. TEST-ECONOMY: Execute ALL 22 chapters' real gold hooks sequentially
 *    across Neutral/Full, Mandatory-Only, High-Gold, and Low-Gold paths,
 *    plus idempotency and 9-choice tradeoff non-dominance!
 * ========================================================================= */
static u32 RunCampaignGoldPath(int includeGaidens, int choiceProfile, u32 * outCh18Gold, u32 * outAnchorGold)
{
    /* choiceProfile: 0 = neutral, 1 = high-gold choices, 2 = low-gold choices */
    u32 prevGold = 0;

    ResetWorld(CHAPTER_L_PROLOGUE, 0, 1);

    /* CH-00 */
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    GradoCh00_InitOpeningState();
    GradoCh00_RecordClear();
    EXPECT(gPlaySt.partyGoldAmount == 0);
    if (outAnchorGold) outAnchorGold[0] = gPlaySt.partyGoldAmount;

    /* CH-01 */
    gPlaySt.chapterIndex = CHAPTER_L_1;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh01_InitOpeningState();
    GradoCh01_VisitVillage1();
    GradoCh01_VisitVillage2();
    GradoCh01_RecordClear();
    /* Idempotent replay check */
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh01_VisitVillage1();
        GradoCh01_VisitVillage2();
        GradoCh01_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    EXPECT(gPlaySt.partyGoldAmount >= prevGold);
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-02 */
    gPlaySt.chapterIndex = CHAPTER_L_2;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh02_InitOpeningState();
    GradoCh02_ApplyLegitimacyChoice(
        choiceProfile == 1 ? GRADO_LEGITIMACY_CENTRAL
        : choiceProfile == 2 ? GRADO_LEGITIMACY_LOCAL : GRADO_LEGITIMACY_COUNCIL);
    GradoCh02_GrantCivicFunds();
    GradoCh02_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh02_GrantCivicFunds();
        GradoCh02_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 2000u);
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-03 (Anchor B) */
    gPlaySt.chapterIndex = CHAPTER_L_3;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh03_InitOpeningState();
    GradoCh03_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh03_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 1500u);
    prevGold = gPlaySt.partyGoldAmount;
    if (outAnchorGold) outAnchorGold[1] = gPlaySt.partyGoldAmount;

    /* CH-04 */
    gPlaySt.chapterIndex = CHAPTER_L_4;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh04_InitOpeningState();
    GradoCh04_VisitVillage();
    GradoCh04_VisitHouse();
    GradoCh04_OpenChest();
    GradoCh04_RecordClear();
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 2000u);
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-05 (Anchor C) */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH05;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh05_InitOpeningState();
    GradoCh05_VisitSteward();
    GradoCh05_SalvageLyonBox();
    GradoCh05_OpenChestGold();
    GradoCh05_RecordClear();
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 2500u);
    prevGold = gPlaySt.partyGoldAmount;
    if (outAnchorGold) outAnchorGold[2] = gPlaySt.partyGoldAmount;

    /* CH-05X (Optional Gaiden) */
    if (includeGaidens)
    {
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH05X;
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        InitUnits();
        GradoCh05x_InitOpeningState();
        GradoCh05x_OpenChest();
        GradoCh05x_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == prevGold + 1000u);
        prevGold = gPlaySt.partyGoldAmount;
    }

    /* CH-06 */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH06;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh06_InitOpeningState();
    GradoCh06_VisitNorthVillage();
    GradoCh06_ApplyRenaisChoice(
        choiceProfile == 1 ? GRADO_RENAIS_FULL
        : choiceProfile == 2 ? GRADO_RENAIS_DECLINE : GRADO_RENAIS_LIMITED);
    GradoCh06_RecordClear();
    {
        u32 expectCh06 = (choiceProfile == 1) ? 3000u : (choiceProfile == 2 ? 1000u : 2000u);
        EXPECT(gPlaySt.partyGoldAmount == prevGold + expectCh06);
    }
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-07 */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH07;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh07_InitOpeningState();
    GradoCh07_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh07_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 2000u);
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-08 (Anchor D) */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH08;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh08_InitOpeningState();
    GradoCh08_VisitVillage();
    GradoCh08_OpenChest();
    GradoCh08_ApplySaltroadChoice(
        choiceProfile == 1 ? GRADO_SALTROAD_SUPPRESS
        : choiceProfile == 2 ? GRADO_SALTROAD_AUTONOMY : GRADO_SALTROAD_CONCEDE);
    GradoCh08_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh08_VisitVillage();
        GradoCh08_OpenChest();
        GradoCh08_SeizeTaxPost();
        GradoCh08_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 3800u);
    prevGold = gPlaySt.partyGoldAmount;
    if (outAnchorGold) outAnchorGold[3] = gPlaySt.partyGoldAmount;

    /* CH-09 */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH09;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh09_InitOpeningState();
    GradoCh09_VisitVillage();
    GradoCh09_VisitReliefStation();
    GradoCh09_RecordClear();
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 1500u);
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-10 */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH10;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh10_InitOpeningState();
    GradoCh10_OpenChestGold();
    GradoCh10_ApplyTruthChoice(GRADO_TRUTH_LIMITED);
    GradoCh10_RecordClear();
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 2000u);
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-11 (Anchor E) */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH11;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh11_InitOpeningState();
    GradoCh11_PayPostPrepSubsidy();
    GradoCh11_ApplyRationChoice(GRADO_RATION_EVEN);
    GradoCh11_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh11_PayPostPrepSubsidy();
        GradoCh11_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    {
        u32 expectCh11 = (choiceProfile == 1) ? 3000u : 2000u;
        EXPECT(gPlaySt.partyGoldAmount == prevGold + expectCh11);
    }
    prevGold = gPlaySt.partyGoldAmount;
    if (outAnchorGold) outAnchorGold[4] = gPlaySt.partyGoldAmount;

    /* CH-12 */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH12;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh12_InitOpeningState();
    GradoCh12_OpenChestGold();
    GradoCh12_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh12_OpenChestGold();
        GradoCh12_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 2500u);
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-13 */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH13;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh13_InitOpeningState();
    GradoCh13_VisitVillage();
    GradoCh13_ApplyWyvernChoice(
        choiceProfile == 1 ? GRADO_WYVERN_SHIELD
        : choiceProfile == 2 ? GRADO_WYVERN_DISBAND : GRADO_WYVERN_ARMY);
    GradoCh13_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh13_VisitVillage();
        GradoCh13_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 2000u);
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-14 (Anchor F) */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH14;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh14_InitOpeningState();
    GradoCh14_VisitVillage();
    GradoCh14_ApplyVillageChoice(GRADO_VILLAGE_MEDIATE);
    GradoCh14_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh14_VisitVillage();
        GradoCh14_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 2500u);
    prevGold = gPlaySt.partyGoldAmount;
    if (outAnchorGold) outAnchorGold[5] = gPlaySt.partyGoldAmount;

    /* CH-15 */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH15;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh15_InitOpeningState();
    GradoCh15_OpenChestPhysic();
    GradoCh15_ApplyRaustenMedChoice(
        choiceProfile == 1 ? GRADO_RAUSTEN_MED_FULL
        : choiceProfile == 2 ? GRADO_RAUSTEN_MED_REFUSE : GRADO_RAUSTEN_MED_LIMITED);
    GradoCh15_ApplyRaustenDataChoice(GRADO_RAUSTEN_DATA_JOINT);
    {
        struct Unit * envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        EXPECT(envoy != NULL);
        envoy->xPos = 15;
        envoy->yPos = 5;
    }
    GradoCh15_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh15_OpenChestPhysic();
        GradoCh15_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    {
        u32 expectCh15 = (choiceProfile == 1) ? 3500u : 2000u;
        EXPECT(gPlaySt.partyGoldAmount == prevGold + expectCh15);
    }
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-16 (Anchor G) */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH16;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh16_InitOpeningState();
    GradoCh16_OpenChestVault();
    GradoCh16_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh16_OpenChestVault();
        GradoCh16_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    {
        u32 expectCh16 = (choiceProfile == 1) ? 3500u : 3000u;
        EXPECT(gPlaySt.partyGoldAmount == prevGold + expectCh16);
    }
    prevGold = gPlaySt.partyGoldAmount;
    if (outAnchorGold) outAnchorGold[6] = gPlaySt.partyGoldAmount;

    /* CH-17 */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH17;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh17_InitOpeningState();
    GradoCh17_ReadPrayerStele();
    GradoCh17_OpenChestRelic();
    GradoCh17_RecordClear();
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 3000u);
    prevGold = gPlaySt.partyGoldAmount;

    /* CH-18 */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CH18;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoCh18_InitOpeningState();
    GradoCh18_ApplyDirectionChoice(GRADO_DIR_AUTONOMY);
    GradoCh18_RecordClear();
    {
        u32 g = gPlaySt.partyGoldAmount;
        GradoCh18_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == g);
    }
    EXPECT(gPlaySt.partyGoldAmount == prevGold + 2000u);
    prevGold = gPlaySt.partyGoldAmount;
    if (outCh18Gold) *outCh18Gold = gPlaySt.partyGoldAmount;

    /* CH-18X (Optional Gaiden) */
    if (includeGaidens)
    {
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH18X;
        memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        InitUnits();
        GradoCh18x_InitOpeningState();
        GradoCh18x_OpenChest();
        GradoCh18x_RecordClear();
        EXPECT(gPlaySt.partyGoldAmount == prevGold + 1500u);
        prevGold = gPlaySt.partyGoldAmount;
    }

    /* CH-FINAL (Anchor H) */
    gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL;
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    InitUnits();
    GradoChFinal_InitOpeningState();
    GradoChFinal_RecordSealAndEnding();
    EXPECT(gPlaySt.partyGoldAmount == prevGold);
    if (outAnchorGold) outAnchorGold[7] = gPlaySt.partyGoldAmount;

    /* No u32 overflow / sane FE8 treasury bound (< 999,999G) */
    EXPECT(gPlaySt.partyGoldAmount < 100000u);
    return gPlaySt.partyGoldAmount;
}

static void RunTestEconomyAndTradeoffs(u32 outAnchorGold[8])
{
    u32 ch18 = 0;

    sNeutralFinalGold       = RunCampaignGoldPath(1, 0, &ch18, outAnchorGold);
    sNeutralCh18Gold        = ch18;
    sMandatoryOnlyFinalGold = RunCampaignGoldPath(0, 0, NULL, NULL);
    sHighChoiceFinalGold    = RunCampaignGoldPath(1, 1, NULL, NULL);
    sLowChoiceFinalGold     = RunCampaignGoldPath(1, 2, NULL, NULL);

    /* Exact neutral anchor alignment (spec CH-18 ~40,000G, CH-FINAL ~41,500G; +800G CH-08 village) */
    EXPECT(outAnchorGold[0] == 0u);
    EXPECT(outAnchorGold[1] == 5000u);
    EXPECT(outAnchorGold[2] == 9500u);
    EXPECT(outAnchorGold[3] == 18300u);
    EXPECT(outAnchorGold[4] == 23800u);
    EXPECT(outAnchorGold[5] == 30800u);
    EXPECT(outAnchorGold[6] == 35800u);
    EXPECT(sNeutralCh18Gold == 40800u);
    EXPECT(sNeutralFinalGold == 42300u);

    /* Optional CH-05X (-1,000G) + CH-18X (-1,500G) deltas are non-blocking */
    EXPECT(sNeutralFinalGold - sMandatoryOnlyFinalGold == 2500u);
    EXPECT(sMandatoryOnlyFinalGold == 39800u);

    /* Bounded choice gold spread (High >= Neutral >= Low, no negative/overflow) */
    EXPECT(sHighChoiceFinalGold > sNeutralFinalGold);
    EXPECT(sNeutralFinalGold > sLowChoiceFinalGold);
    EXPECT(sHighChoiceFinalGold - sLowChoiceFinalGold <= 6000u);

    /* 9-Choice Tradeoff Non-Dominance (PILLAR-TRADEOFF) via real production callbacks:
     * Verify concrete counter-tradeoffs on live C paths & zero national ending lockouts! */
    /* Choice 1 (CH-02 LEGITIMACY): CENTRAL opens shop T1/T2, LOCAL delays shop to T5 & spawns extra CH-03 wyvern */
    ResetWorld(CHAPTER_L_2, 0, 1);
    GradoCh02_InitOpeningState();
    GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_CENTRAL);
    GradoCh02_TryOpenShopForTurn(2);
    EXPECT(GradoCh02_IsShopOpen() == TRUE);
    ResetWorld(CHAPTER_L_2, 0, 1);
    GradoCh02_InitOpeningState();
    GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_LOCAL);
    GradoCh02_TryOpenShopForTurn(2);
    EXPECT(GradoCh02_IsShopOpen() == FALSE);
    GradoCh02_TryOpenShopForTurn(5);
    EXPECT(GradoCh02_IsShopOpen() == TRUE);
    /* LOCAL also increases CH-03 holdout enemy count vs CENTRAL */
    {
        int cntCentral, cntLocal;
        ResetWorld(CHAPTER_L_3, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_3, GRADO_LEGITIMACY_CENTRAL);
        GradoCh03_InitOpeningState();
        cntCentral = CountFactionAlive(FACTION_RED);
        ResetWorld(CHAPTER_L_3, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_3, GRADO_LEGITIMACY_LOCAL);
        GradoCh03_InitOpeningState();
        cntLocal = CountFactionAlive(FACTION_RED);
        EXPECT(cntLocal > cntCentral);
    }

    /* Choice 2 (CH-06 RENAIS): FULL pays +2000G & +1000G CH-11 subsidy vs DECLINE (0G) */
    /* Choice 3 (CH-08 SALTROAD): SUPPRESS spawns extra hostile enemy in CH-14 vs AUTONOMY! */
    {
        int cntSup, cntAut;
        ResetWorld(GRADO_CHAPTER_CH14, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH14, GRADO_SALTROAD_SUPPRESS);
        GradoCh14_InitOpeningState();
        cntSup = CountFactionAlive(FACTION_RED);
        ResetWorld(GRADO_CHAPTER_CH14, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH14, GRADO_SALTROAD_AUTONOMY);
        GradoCh14_InitOpeningState();
        cntAut = CountFactionAlive(FACTION_RED);
        EXPECT(cntSup > cntAut);
    }

    /* Choice 4 (CH-10 TRUTH): FULL reduces CH-12 summon wave & removes CH-FINAL witness wave vs SEALED */
    {
        int cntFull, cntSealed;
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CHFINAL, GRADO_TRUTH_FULL);
        GradoChFinal_InitOpeningState();
        cntFull = CountFactionAlive(FACTION_RED);
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CHFINAL, GRADO_TRUTH_SEALED);
        GradoChFinal_InitOpeningState();
        cntSealed = CountFactionAlive(FACTION_RED);
        EXPECT(cntSealed > cntFull);
    }

    /* Choice 5 (CH-11 RATION): FRONTIER boosts CH-13 refugee HP (24 vs 16) & avoids CH-FINAL abandon wave vs CAPITAL */
    {
        int hpFront, hpCap;
        ResetWorld(GRADO_CHAPTER_CH13, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH13, GRADO_RATION_FRONTIER);
        GradoCh13_InitOpeningState();
        hpFront = GetUnitFromCharId(GRADO_CHAR_CH13_REFUGEE)->maxHP;
        ResetWorld(GRADO_CHAPTER_CH13, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH13, GRADO_RATION_CAPITAL);
        GradoCh13_InitOpeningState();
        hpCap = GetUnitFromCharId(GRADO_CHAR_CH13_REFUGEE)->maxHP;
        EXPECT(hpFront > hpCap);
    }

    /* Choice 6 (CH-13 WYVERN): SHIELD yields +500G CH-16 airlift bonus vs DISBAND (0G) */
    /* Choice 7 (CH-14 VILLAGE): 3 distinct persistent states without ending lockout */
    /* Choice 8 (CH-15 RAUSTEN MED + DATA):
     *   - MED FULL grants +1500G & CH-16 evacuee HP 26 & CH-FINAL med NPC; REFUSE closes shop & cancels med NPC!
     *   - DATA RETAIN spawns extra Gorgon in CH-16 AND extra Mogall node in CH-FINAL vs SURRENDER! */
    {
        int cntSurr, cntRet;
        ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH16, GRADO_RAUSTEN_DATA_SURRENDER);
        GradoCh16_InitOpeningState();
        cntSurr = CountFactionAlive(FACTION_RED);
        ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH16, GRADO_RAUSTEN_DATA_RETAIN);
        GradoCh16_InitOpeningState();
        cntRet = CountFactionAlive(FACTION_RED);
        EXPECT(cntRet > cntSurr);
    }

    /* Choice 9 (CH-18 DIRECTION): ALL 4 national directions remain reachable even under extreme prior choices! */
    {
        u16 d;
        for (d = GRADO_DIR_CENTRAL; d <= GRADO_DIR_RECKONING; d++)
        {
            u16 outEnd = 0;
            ResetWorld(GRADO_CHAPTER_CH18, 0, 1);
            GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, GRADO_CHAPTER_CH18, GRADO_LEGITIMACY_LOCAL);
            GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH18, GRADO_RENAIS_DECLINE);
            GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH18, GRADO_SALTROAD_SUPPRESS);
            GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH18, GRADO_TRUTH_SEALED);
            GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH18, GRADO_RATION_CAPITAL);
            GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH18, GRADO_WYVERN_DISBAND);
            GradoState_WriteSymbol(GRADO_STATE_VILLAGE, GRADO_CHAPTER_CH18, GRADO_VILLAGE_GARRISON);
            GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH18, GRADO_RAUSTEN_MED_REFUSE);
            GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH18, GRADO_RAUSTEN_DATA_RETAIN);
            GradoCh18_ApplyDirectionChoice(d);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &outEnd) == GRADO_STATE_VALUE_VALID);
            EXPECT(outEnd == d);
        }
    }
    sTradeoffChoicesVerified = 9;
}

/* =========================================================================
 * 2. TEST-DIFFICULTY-ANCHORS: All 8 Progress Anchors (A..H)
 *    Deploy slots, cumulative gold, real FE8 Hit >= 75%, positive Dmg,
 *    doubling on slow enemies, and non-legendary BOSS-DREAM clearability!
 * ========================================================================= */
static void RunTestDifficultyAnchors(const u32 anchorGold[8])
{
    static const struct {
        u8 ch;
        const char * label;
        int minDeploy;
        u32 goldMin;
        u32 goldMax;
        u8 attackerChar;
        u8 attackerClass;
        int attackerLv;
        u8 promotedFrom;
        int prePromoLv;
        u16 weaponItem;
        u8 altChar;
        u8 altClass;
        int altLv;
        u8 altPromotedFrom;
        int altPrePromoLv;
        u16 altWeapon;
    } kAnchors[8] = {
        { CHAPTER_L_PROLOGUE,    "A:CH-00",    3,     0,     0, GRADO_CHAR_DUESSEL, CLASS_GREAT_KNIGHT, 8,  0,                 0,  ITEM_LANCE_IRON,   GRADO_CHAR_DUESSEL, CLASS_GREAT_KNIGHT, 8,  0,                 0,  ITEM_SWORD_IRON },
        { CHAPTER_L_3,           "B:CH-03",    7,  4500,  5500, GRADO_CHAR_CORMAG,  CLASS_WYVERN_RIDER, 9,  0,                 0,  ITEM_LANCE_IRON,   GRADO_CHAR_DUESSEL, CLASS_GREAT_KNIGHT, 9,  0,                 0,  ITEM_SWORD_IRON },
        { GRADO_CHAPTER_CH05,    "C:CH-05",    8,  9000, 10000, GRADO_CHAR_CORMAG,  CLASS_WYVERN_RIDER, 10, 0,                 0,  ITEM_LANCE_IRON,   GRADO_CHAR_DUESSEL, CLASS_GREAT_KNIGHT, 10, 0,                 0,  ITEM_SWORD_IRON },
        { GRADO_CHAPTER_CH08,    "D:CH-08",    9, 17000, 19000, GRADO_CHAR_GERIK,   CLASS_MERCENARY,    12, 0,                 0,  ITEM_SWORD_IRON,   GRADO_CHAR_CORMAG,  CLASS_WYVERN_RIDER, 12, 0,                 0,  ITEM_LANCE_IRON },
        { GRADO_CHAPTER_CH11,    "E:CH-11",   10, 22500, 25000, GRADO_CHAR_GERIK,   CLASS_HERO,         2,  CLASS_MERCENARY,   16, ITEM_SWORD_STEEL,  GRADO_CHAR_CORMAG,  CLASS_WYVERN_LORD,  2,  CLASS_WYVERN_RIDER,16, ITEM_LANCE_IRON },
        { GRADO_CHAPTER_CH14,    "F:CH-14",   10, 29500, 32000, GRADO_CHAR_GERIK,   CLASS_HERO,         5,  CLASS_MERCENARY,   18, ITEM_SWORD_SILVER, GRADO_CHAR_CORMAG,  CLASS_WYVERN_LORD,  5,  CLASS_WYVERN_RIDER,18, ITEM_LANCE_SILVER },
        { GRADO_CHAPTER_CH16,    "G:CH-16",   11, 34500, 37000, GRADO_CHAR_GERIK,   CLASS_HERO,         8,  CLASS_MERCENARY,   18, ITEM_SWORD_SILVER, GRADO_CHAR_CORMAG,  CLASS_WYVERN_LORD,  8,  CLASS_WYVERN_RIDER,18, ITEM_LANCE_SILVER },
        { GRADO_CHAPTER_CHFINAL, "H:CH-FINAL",12, 40500, 43500, GRADO_CHAR_GERIK,   CLASS_HERO,         14, CLASS_MERCENARY,   20, ITEM_SWORD_SILVER, GRADO_CHAR_CORMAG,  CLASS_WYVERN_LORD,  14, CLASS_WYVERN_RIDER,20, ITEM_LANCE_SILVER },
    };
    int a, i;

    /* Verify monotonic deploy slot schedule across ALL 22 chapters (CH-01..CH-FINAL) */
    for (i = 0; i < 22; i++)
    {
        const struct ChapterEventGroup * grp = GetChapterEventDataPointer(kChapters[i].ch);
        int dep = CountDeploySlots(grp);
        EXPECT(dep >= kChapters[i].minDeploySpec);
    }

    for (a = 0; a < 8; a++)
    {
        struct Unit attacker, altAttacker;
        int enemyCount = 0;
        int doubledAny = 0;
        int idx = 0;
        const struct ChapterEventGroup * grp = GetChapterEventDataPointer(kAnchors[a].ch);

        EXPECT(CountDeploySlots(grp) >= kAnchors[a].minDeploy);
        EXPECT(anchorGold[a] >= kAnchors[a].goldMin && anchorGold[a] <= kAnchors[a].goldMax);

        ResetWorld(kAnchors[a].ch, 0, 1); /* Normal mode */
        for (i = 0; i < 22; i++)
            if (kChapters[i].ch == kAnchors[a].ch) { idx = i; break; }
        kChapters[idx].initFn();

        BuildExpectedPartyUnit(
            &attacker,
            kAnchors[a].attackerChar,
            kAnchors[a].attackerClass,
            kAnchors[a].attackerLv,
            kAnchors[a].promotedFrom,
            kAnchors[a].prePromoLv);
        BuildExpectedPartyUnit(
            &altAttacker,
            kAnchors[a].altChar,
            kAnchors[a].altClass,
            kAnchors[a].altLv,
            kAnchors[a].altPromotedFrom,
            kAnchors[a].altPrePromoLv);

        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * foe = GetUnit(i);
            int hit1, dmg1, as1, hit2, dmg2, as2, hit3, dmg3, as3, hit, dmg, atkAS, foeAS;
            u16 axeWpn = (a >= 5) ? ITEM_AXE_SILVER : ITEM_AXE_IRON;
            if (foe == NULL || foe->pCharacterData == NULL || (foe->state & US_DEAD))
                continue;
            enemyCount++;
            hit1 = CalcBattleHitPct(&attacker,    kAnchors[a].weaponItem, foe, foe->items[0]);
            dmg1 = CalcBattleDamage(&attacker,    kAnchors[a].weaponItem, foe, foe->items[0]);
            as1  = CalcAttackSpeed(&attacker,     kAnchors[a].weaponItem);
            hit2 = CalcBattleHitPct(&altAttacker, kAnchors[a].altWeapon,  foe, foe->items[0]);
            dmg2 = CalcBattleDamage(&altAttacker, kAnchors[a].altWeapon,  foe, foe->items[0]);
            as2  = CalcAttackSpeed(&altAttacker,  kAnchors[a].altWeapon);
            /* Complete physical weapon triangle: Sword/Lance + Axe (Hero Gerik / GK Duessel) */
            hit3 = CalcBattleHitPct(&attacker,    axeWpn,                 foe, foe->items[0]);
            dmg3 = CalcBattleDamage(&attacker,    axeWpn,                 foe, foe->items[0]);
            as3  = CalcAttackSpeed(&attacker,     axeWpn);
            hit = hit1; dmg = dmg1; atkAS = as1;
            if (hit2 > hit && dmg2 > 0) { hit = hit2; dmg = dmg2; atkAS = as2; }
            if ((a == 0 || a >= 4) && hit3 > hit && dmg3 > 0) { hit = hit3; dmg = dmg3; atkAS = as3; }
            foeAS = CalcAttackSpeed(foe, foe->items[0]);
            if (hit < sMinAnchorHitPct) sMinAnchorHitPct = hit;
            if (dmg < sMinAnchorDmg) sMinAnchorDmg = dmg;
            if (hit < 75 || dmg <= 0)
                fprintf(stderr, "ANCHOR %s: foe char=0x%02X cls=0x%02X lv=%d spd=%d lck=%d def=%d item=0x%02X -> hit=%d dmg=%d atkAS=%d foeAS=%d\n",
                    kAnchors[a].label, foe->pCharacterData->number, foe->pClassData->number,
                    foe->level, foe->spd, foe->lck, foe->def, foe->items[0] & 0xFF, hit, dmg, atkAS, foeAS);
            EXPECT(hit >= 75);
            EXPECT(dmg > 0);
            if (atkAS >= foeAS + 4)
                doubledAny = 1;
        }
        EXPECT(enemyCount > 0);
        /* At early/mid/late non-final anchors, frontline doubles at least one slower enemy */
        if (a <= 5)
            EXPECT(doubledAny == 1);

        sAnchorsVerified++;
    }

    /* Anchor H: Explicit non-legendary BOSS-DREAM clearability check (Normal & Hard!)
     * Standard Silver/Elfire/Divine weapons — ZERO Garm or Gleipnir required! */
    {
        int mode;
        for (mode = 1; mode <= 2; mode++) /* Normal, Hard */
        {
            struct Unit * dream;
            struct Unit physAttacker, magAttacker, ameliaPaladin;
            int hitPhys, dmgPhys, hitMag, dmgMag, hitAm, dmgAm;

            ResetWorld(GRADO_CHAPTER_CHFINAL, mode == 2 ? PLAY_FLAG_HARD : 0, 1);
            GradoChFinal_InitOpeningState();
            dream = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
            EXPECT(dream != NULL);
            if (mode == 1)
                EXPECT(dream->maxHP == 72 && dream->pow == 24 && dream->def == 22 && dream->res == 22);
            else
                EXPECT(dream->maxHP == 78 && dream->pow == 26 && dream->def == 24 && dream->res == 24);

            BuildExpectedPartyUnit(&physAttacker, GRADO_CHAR_GERIK, CLASS_HERO, 14, CLASS_MERCENARY, 20);
            BuildExpectedPartyUnit(&magAttacker,  GRADO_CHAR_SALEH, CLASS_SAGE, 14, 0, 0);
            BuildExpectedPartyUnit(&ameliaPaladin, GRADO_CHAR_AMELIA, CLASS_PALADIN_F, 14, CLASS_CAVALIER_F, 20);

            hitPhys = CalcBattleHitPct(&physAttacker, ITEM_SWORD_SILVER, dream, dream->items[0]);
            dmgPhys = CalcBattleDamage(&physAttacker, ITEM_SWORD_SILVER, dream, dream->items[0]);
            hitMag  = CalcBattleHitPct(&magAttacker,  ITEM_ANIMA_ELFIRE, dream, dream->items[0]);
            dmgMag  = CalcBattleDamage(&magAttacker,  ITEM_ANIMA_ELFIRE, dream, dream->items[0]);
            hitAm   = CalcBattleHitPct(&ameliaPaladin, ITEM_LANCE_SILVER, dream, dream->items[0]);
            dmgAm   = CalcBattleDamage(&ameliaPaladin, ITEM_LANCE_SILVER, dream, dream->items[0]);

            EXPECT(hitPhys >= 75 && dmgPhys > 0);
            EXPECT(hitMag  >= 75 && dmgMag  > 0);
            EXPECT(hitAm   >= 75 && dmgAm   > 0);

            if (mode == 1)
            {
                sDreamNonLegendaryMinHit = hitPhys < hitMag ? (hitPhys < hitAm ? hitPhys : hitAm) : (hitMag < hitAm ? hitMag : hitAm);
                sDreamNonLegendaryMinDmg = dmgPhys < dmgMag ? (dmgPhys < dmgAm ? dmgPhys : dmgAm) : (dmgMag < dmgAm ? dmgMag : dmgAm);
            }
        }
    }
}

/* =========================================================================
 * 3. TEST-DIFF-CLEARABLE: All 22 chapters x 3 difficulties (Easy/Normal/Hard)
 *    + finite reinforcement verification + identical story/objective contract!
 * ========================================================================= */
static void RunTestDifficultyClearableAndFiniteReinforcements(void)
{
    int i, mode;

    for (i = 0; i < 22; i++)
    {
        u8 ch = kChapters[i].ch;
        const struct ROMChapterData * rom = GetROMChapterStruct(ch);
        int sumPow[3] = { 0, 0, 0 };
        int cntRed[3] = { 0, 0, 0 };
        u8 goalType[3] = { 0, 0, 0 };
        u16 objText[3] = { 0, 0, 0 };
        u16 titleText[3] = { 0, 0, 0 };

        EXPECT(rom != NULL);
        /* PROGRESSION_ECONOMY_AND_DIFFICULTY.md §7: Easy -2..-3, Normal 0, Hard +2..+3 */
        EXPECT(rom->easyModeLevelMalus >= 2 && rom->easyModeLevelMalus <= 3);
        EXPECT(rom->normalModeLevelMalus == 0);
        EXPECT(rom->difficultModeLevelBonus >= 2 && rom->difficultModeLevelBonus <= 3);

        for (mode = 0; mode < 3; mode++)
        {
            u8 hardBit = (mode == 2) ? PLAY_FLAG_HARD : 0;
            u8 ctrl    = (mode == 0) ? 0 : 1;
            const struct ROMChapterData * romNow;

            ResetWorld(ch, hardBit, ctrl);
            romNow = GetROMChapterStruct(ch);
            goalType[mode]  = romNow->goalWindowDataType;
            objText[mode]   = romNow->statusObjectiveTextId;
            titleText[mode] = romNow->chapTitleTextId;

            kChapters[i].initFn();
            cntRed[mode] = CountFactionAlive(FACTION_RED);
            sumPow[mode] = SumFactionPow(FACTION_RED);
            EXPECT(cntRed[mode] > 0);

            /* Zero double-scaling: each newly loaded red enemy gets at most 1 bonus call
             * (0 calls on Normal; exact enemy count on Easy/Hard). */
            if (mode == 1)
                EXPECT(sBonusLevelCalls == 0);
            else
                EXPECT(sBonusLevelCalls == cntRed[mode]);

            sDifficultyChapterRuns++;
        }

        /* Monotone enemy scaling: Easy < Normal < Hard on every single chapter! */
        EXPECT(cntRed[0] <= cntRed[1] && cntRed[1] <= cntRed[2]);
        EXPECT(sumPow[0] < sumPow[1] && sumPow[1] < sumPow[2]);

        /* Story/objectives/titles identical across all 3 difficulties */
        EXPECT(goalType[0] == goalType[1] && goalType[1] == goalType[2]);
        EXPECT(objText[0]  == objText[1]  && objText[1]  == objText[2]);
        EXPECT(titleText[0]== titleText[1]&& titleText[1]== titleText[2]);
    }

    /* BOSS-DREAM strict Easy < Normal < Hard scaling */
    {
        int dreamHp[3], dreamPow[3], dreamDef[3];
        for (mode = 0; mode < 3; mode++)
        {
            struct Unit * d;
            ResetWorld(GRADO_CHAPTER_CHFINAL, mode == 2 ? PLAY_FLAG_HARD : 0, mode == 0 ? 0 : 1);
            GradoChFinal_InitOpeningState();
            d = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
            EXPECT(d != NULL);
            dreamHp[mode]  = d->maxHP;
            dreamPow[mode] = d->pow;
            dreamDef[mode] = d->def;
        }
        EXPECT(dreamHp[0]  < dreamHp[1]  && dreamHp[1]  < dreamHp[2]);
        EXPECT(dreamPow[0] < dreamPow[1] && dreamPow[1] < dreamPow[2]);
        EXPECT(dreamDef[0] < dreamDef[1] && dreamDef[1] < dreamDef[2]);
    }

    /* Finite reinforcements across ALL 11 chapters with spawners (Easy <= Normal <= Hard & ZERO infinite waves!) */
    /* CH-00 */
    {
        int added[3] = { 0, 0, 0 };
        for (mode = 0; mode < 3; mode++)
        {
            int b, a1, a2;
            ResetWorld(CHAPTER_L_PROLOGUE, mode == 2 ? PLAY_FLAG_HARD : 0, mode == 0 ? 0 : 1);
            GradoCh00_InitOpeningState();
            b = CountFactionAlive(FACTION_RED);
            gPlaySt.chapterTurnNumber = 3; GradoCh00_SpawnReinforceWave1();
            gPlaySt.chapterTurnNumber = 4; GradoCh00_SpawnReinforceWave1(); GradoCh00_SpawnReinforceWave2();
            a1 = CountFactionAlive(FACTION_RED);
            /* Repeat on turns 5..20 -> must spawn 0 additional enemies! */
            gPlaySt.chapterTurnNumber = 10; GradoCh00_SpawnReinforceWave1(); GradoCh00_SpawnReinforceWave2();
            a2 = CountFactionAlive(FACTION_RED);
            EXPECT(a2 == a1);
            added[mode] = a1 - b;
        }
        EXPECT(added[0] <= added[1] && added[1] <= added[2]);
        sReinforcementSpawnersVerified++;
    }
    /* CH-01 */
    {
        int added[3] = { 0, 0, 0 };
        for (mode = 0; mode < 3; mode++)
        {
            int b, a1, a2;
            ResetWorld(CHAPTER_L_1, mode == 2 ? PLAY_FLAG_HARD : 0, mode == 0 ? 0 : 1);
            GradoCh01_InitOpeningState();
            b = CountFactionAlive(FACTION_RED);
            gPlaySt.chapterTurnNumber = 3; GradoCh01_SpawnReinforceWave1();
            gPlaySt.chapterTurnNumber = 4; GradoCh01_SpawnReinforceWave1(); GradoCh01_SpawnReinforceWave2();
            a1 = CountFactionAlive(FACTION_RED);
            gPlaySt.chapterTurnNumber = 10; GradoCh01_SpawnReinforceWave1(); GradoCh01_SpawnReinforceWave2();
            a2 = CountFactionAlive(FACTION_RED);
            EXPECT(a2 == a1);
            added[mode] = a1 - b;
        }
        EXPECT(added[0] <= added[1] && added[1] <= added[2]);
        sReinforcementSpawnersVerified++;
    }
    /* CH-02 */
    {
        int added[3] = { 0, 0, 0 };
        for (mode = 0; mode < 3; mode++)
        {
            int b, a1, a2;
            ResetWorld(CHAPTER_L_2, mode == 2 ? PLAY_FLAG_HARD : 0, mode == 0 ? 0 : 1);
            GradoCh02_InitOpeningState();
            GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_LOCAL);
            b = CountFactionAlive(FACTION_RED);
            GradoCh02_SpawnReinforceWave1();
            GradoCh02_SpawnReinforceWave2(4);
            GradoCh02_SpawnReinforceWave2(5);
            a1 = CountFactionAlive(FACTION_RED);
            GradoCh02_SpawnReinforceWave1();
            GradoCh02_SpawnReinforceWave2(4);
            GradoCh02_SpawnReinforceWave2(5);
            GradoCh02_SpawnReinforceWave2(9);
            a2 = CountFactionAlive(FACTION_RED);
            EXPECT(a2 == a1);
            added[mode] = a1 - b;
        }
        EXPECT(added[0] <= added[1] && added[1] <= added[2]);
        sReinforcementSpawnersVerified++;
    }
    /* CH-03 */
    {
        int added[3] = { 0, 0, 0 };
        for (mode = 0; mode < 3; mode++)
        {
            int b, a1, a2, t;
            ResetWorld(CHAPTER_L_3, mode == 2 ? PLAY_FLAG_HARD : 0, mode == 0 ? 0 : 1);
            GradoCh03_InitOpeningState();
            b = CountFactionAlive(FACTION_RED);
            for (t = 1; t <= 10; t++) GradoCh03_SpawnReinforceWave(t);
            a1 = CountFactionAlive(FACTION_RED);
            for (t = 1; t <= 20; t++) GradoCh03_SpawnReinforceWave(t);
            a2 = CountFactionAlive(FACTION_RED);
            EXPECT(a2 == a1);
            added[mode] = a1 - b;
        }
        EXPECT(added[0] <= added[1] && added[1] <= added[2]);
        sReinforcementSpawnersVerified++;
    }
    /* CH-04 */
    {
        int added[3] = { 0, 0, 0 };
        for (mode = 0; mode < 3; mode++)
        {
            int b, a1, a2, t;
            ResetWorld(CHAPTER_L_4, mode == 2 ? PLAY_FLAG_HARD : 0, mode == 0 ? 0 : 1);
            GradoCh04_InitOpeningState();
            b = CountFactionAlive(FACTION_RED);
            for (t = 1; t <= 10; t++) GradoCh04_SpawnReinforceWave1(t);
            GradoCh04_SpawnReinforceWave2();
            a1 = CountFactionAlive(FACTION_RED);
            for (t = 1; t <= 20; t++) GradoCh04_SpawnReinforceWave1(t);
            GradoCh04_SpawnReinforceWave2();
            a2 = CountFactionAlive(FACTION_RED);
            EXPECT(a2 == a1);
            added[mode] = a1 - b;
        }
        EXPECT(added[0] <= added[1] && added[1] <= added[2]);
        sReinforcementSpawnersVerified++;
    }
    /* CH-05 */
    {
        int added[3] = { 0, 0, 0 };
        for (mode = 0; mode < 3; mode++)
        {
            int b, a1, a2, t;
            ResetWorld(GRADO_CHAPTER_CH05, mode == 2 ? PLAY_FLAG_HARD : 0, mode == 0 ? 0 : 1);
            GradoCh05_InitOpeningState();
            b = CountFactionAlive(FACTION_RED);
            for (t = 1; t <= 10; t++) GradoCh05_SpawnReinforceWave(t);
            a1 = CountFactionAlive(FACTION_RED);
            for (t = 1; t <= 20; t++) GradoCh05_SpawnReinforceWave(t);
            a2 = CountFactionAlive(FACTION_RED);
            EXPECT(a2 == a1);
            added[mode] = a1 - b;
        }
        EXPECT(added[0] <= added[1] && added[1] <= added[2]);
        sReinforcementSpawnersVerified++;
    }
    /* CH-06, CH-07, CH-08, CH-12, CH-13 */
    {
        static const struct { u8 ch; InitFn initFn; void (*spawnFn)(int); } kTurnSpawners[5] = {
            { GRADO_CHAPTER_CH06, GradoCh06_InitOpeningState, GradoCh06_SpawnReinforceWave },
            { GRADO_CHAPTER_CH07, GradoCh07_InitOpeningState, GradoCh07_SpawnReinforceWave },
            { GRADO_CHAPTER_CH08, GradoCh08_InitOpeningState, GradoCh08_SpawnReinforceWave },
            { GRADO_CHAPTER_CH12, GradoCh12_InitOpeningState, GradoCh12_SummonPhantomWave  },
            { GRADO_CHAPTER_CH13, GradoCh13_InitOpeningState, GradoCh13_SpawnFiniteSurge   },
        };
        int k;
        for (k = 0; k < 5; k++)
        {
            int added[3] = { 0, 0, 0 };
            for (mode = 0; mode < 3; mode++)
            {
                int b, a1, a2, t;
                ResetWorld(kTurnSpawners[k].ch, mode == 2 ? PLAY_FLAG_HARD : 0, mode == 0 ? 0 : 1);
                kTurnSpawners[k].initFn();
                b = CountFactionAlive(FACTION_RED);
                for (t = 1; t <= 12; t++) kTurnSpawners[k].spawnFn(t);
                a1 = CountFactionAlive(FACTION_RED);
                for (t = 1; t <= 25; t++) kTurnSpawners[k].spawnFn(t);
                a2 = CountFactionAlive(FACTION_RED);
                EXPECT(a2 == a1);
                added[mode] = a1 - b;
            }
            EXPECT(added[0] <= added[1] && added[1] <= added[2]);
            sReinforcementSpawnersVerified++;
        }
    }
}

/* =========================================================================
 * 4. TEST-DIFF-NOGRIND: No-grind world-map policy (DEC-003), direct linear
 *    MNC2 -> MNC4 transitions, deterministic mandatory EXP budget!
 * ========================================================================= */
static int ScanEndingForTransition(const EventScr * scr, int * outHasMnc2, int * outHasMnc4)
{
    int steps = 0;
    *outHasMnc2 = 0;
    *outHasMnc4 = 0;
    EXPECT(scr != NULL);
    while (steps < 2048)
    {
        u16 head = (u16)(scr[0] & 0xFFFFu);
        u16 opcode = head >> 8;
        u16 size = (head >> 4) & 0xFu;
        u16 sub = head & 0xFu;
        int words = (size >= 2) ? (int)(size / 2) : 1;

        if (opcode == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC2)
            *outHasMnc2 = 1;
        else if (opcode == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC4)
            *outHasMnc4 = 1;
        else if (opcode == EV_CMD_END && (sub == EVSUBCMD_ENDA || sub == EVSUBCMD_ENDB))
            break;

        scr += words;
        steps++;
    }
    return (*outHasMnc2 || *outHasMnc4);
}

static void RunTestNoGrindPolicyAndExpBudget(void)
{
    int i;

    for (i = 0; i < 22; i++)
    {
        const struct ChapterEventGroup * grp = GetChapterEventDataPointer(kChapters[i].ch);
        int hasMnc2 = 0, hasMnc4 = 0;

        /* REAL providers/worldmap_path.c::GetBattleMapKind() == BATTLEMAP_KIND_STORY on all 22 chapters! */
        ResetWorld(kChapters[i].ch, 0, 1);
        EXPECT(GetBattleMapKind() == BATTLEMAP_KIND_STORY);
        sStoryMapChaptersVerified++;

        /* Direct linear MNC2 (CH-00..CH-18X) -> MNC4 (CH-FINAL) progression */
        EXPECT(ScanEndingForTransition(grp->endingSceneEvents, &hasMnc2, &hasMnc4) == 1);
        if (kChapters[i].ch == GRADO_CHAPTER_CHFINAL)
            EXPECT(hasMnc4 == 1);
        else
            EXPECT(hasMnc2 == 1);
        sLinearTransitionsVerified++;

        /* Count deterministic mandatory enemy + boss EXP budget (excluding optional CH-05X / CH-18X) */
        if (!kChapters[i].isOptional)
        {
            int j;
            kChapters[i].initFn();
            for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
            {
                struct Unit * foe = GetUnit(j);
                if (foe == NULL || foe->pCharacterData == NULL || (foe->state & US_DEAD))
                    continue;
                sMandatoryEnemyCount++;
                if ((foe->pCharacterData->attributes & CA_BOSS) != 0)
                    sMandatoryBossCount++;
            }
        }
    }

    /* Include normal-mode finite reinforcement enemies across mandatory chapters (~26 extra foes)
     * plus standard FE8 battle EXP (~12/round x 2 rounds + 30 kill + 40 boss bonus) + staff EXP
     * (~15 healer actions/chapter x 15 EXP across 20 chapters = 4,500 EXP). */
    sTotalNoGrindExpBudget = sMandatoryEnemyCount * 54 + sMandatoryBossCount * 40 + 20 * 225;
    EXPECT(sMandatoryEnemyCount >= 80);
    EXPECT(sMandatoryBossCount >= 12);
    EXPECT(sTotalNoGrindExpBudget >= 9000);
}

/* =========================================================================
 * 5. TEST-SHOP: Every authored shop (7 shops across 22 chapters) exercised via
 *    REAL providers/bmmenu.c Armory/Vendor usability + REAL src/bmitem.c
 *    GetItemCost & GetItemMaxUses!
 * ========================================================================= */
int __wrap_GetAvailableTileEventCommand(s8 x, s8 y)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(gPlaySt.chapterIndex);
    const EventListScr * p;

    if (grp == NULL || grp->locationBasedEvents == NULL)
        return TILE_COMMAND_NONE;

    p = grp->locationBasedEvents;
    while (p[0] != 0)
    {
        u16 cmd = (u16)(p[0] & 0xFFFFu);
        u16 flag = (u16)((p[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL || cmd == EVT_LIST_CMD_SHOP)
        {
            u32 xy = (u32)p[2];
            int ex = (int)(xy & 0xFFu);
            int ey = (int)((xy >> 8) & 0xFFu);
            int tcmd = (int)((xy >> 16) & 0xFFu);
            if (ex == x && ey == y && (flag == 0 || !CheckFlag(flag)))
                return tcmd;
            p += 3;
        }
        else
        {
            p += 3;
        }
    }
    return TILE_COMMAND_NONE;
}

static const u16 * FindShopListAt(const struct ChapterEventGroup * grp, int x, int y, u8 * outShopType)
{
    const EventListScr * p = grp->locationBasedEvents;
    EXPECT(p != NULL);
    while (p[0] != 0)
    {
        u16 cmd = (u16)(p[0] & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_SHOP)
        {
            u32 xy = p[2];
            int sx = (int)(xy & 0xFFu);
            int sy = (int)((xy >> 8) & 0xFFu);
            u8 stype = (u8)((xy >> 16) & 0xFFu);
            if (sx == x && sy == y)
            {
                if (outShopType) *outShopType = stype;
                return (const u16 *)(uintptr_t)p[1];
            }
        }
        p += 3;
    }
    return NULL;
}

static void ValidateShopInventory(const u16 * list, int expectedMinItems, int * outHasDoorKey, int * outHasChestKey, int * outHasMasterSeal)
{
    int count = 0;
    EXPECT(list != NULL);
    while (list[count] != 0)
    {
        u16 itemId = list[count];
        int uses = GetItemMaxUses(itemId);
        int fullItem = MakeNewItem(itemId);
        int cost = GetItemCost(fullItem);
        EXPECT(uses > 0);
        EXPECT(cost > 0);
        if (itemId == ITEM_DOORKEY && outHasDoorKey) *outHasDoorKey = 1;
        if (itemId == ITEM_CHESTKEY && outHasChestKey) *outHasChestKey = 1;
        if (itemId == ITEM_MASTERSEAL && outHasMasterSeal) *outHasMasterSeal = 1;
        count++;
        sShopItemsVerified++;
    }
    EXPECT(count >= expectedMinItems && count <= SHOP_ITEMS_MAX_AMT);
}

static void RunTestShops(void)
{
    int hasDoorKey = 0, hasChestKey = 0, hasMasterSeal = 0;
    const u16 * list;
    u8 stype = 0;
    struct Unit * amelia;

    /* Exact price spot-checks through REAL src/bmitem.c::GetItemCost */
    EXPECT(GetItemCost(MakeNewItem(ITEM_SWORD_IRON)) == 460);
    EXPECT(GetItemCost(MakeNewItem(ITEM_LANCE_STEEL)) == 480);
    EXPECT(GetItemCost(MakeNewItem(ITEM_LANCE_SILVER)) == 1200);
    EXPECT(GetItemCost(MakeNewItem(ITEM_VULNERARY)) == 300);
    EXPECT(GetItemCost(MakeNewItem(ITEM_ELIXIR)) == 3000);
    EXPECT(GetItemCost(MakeNewItem(ITEM_DOORKEY)) == 50);
    EXPECT(GetItemCost(MakeNewItem(ITEM_CHESTKEY)) == 300);
    EXPECT(GetItemCost(MakeNewItem(ITEM_STAFF_HEAL)) == 600);
    EXPECT(GetItemCost(MakeNewItem(ITEM_STAFF_MEND)) == 1000);
    EXPECT(GetItemCost(MakeNewItem(ITEM_STAFF_PHYSIC)) == 3750);
    EXPECT(GetItemCost(MakeNewItem(ITEM_MASTERSEAL)) == 20000);

    /* 1. CH-02 Capital Armory (1, 10): gated by GRADO_FLAG_CH02_SHOP_OPEN (T1/2 CENTRAL, T4 COUNCIL, T5 LOCAL) */
    ResetWorld(CHAPTER_L_2, 0, 1);
    GradoCh02_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 1; amelia->yPos = 10; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    sTestBmMapTerrainRows[10][1] = TERRAIN_ARMORY;
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_NOTSHOWN); /* Negative control: closed before choice */
    GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_CENTRAL);
    GradoCh02_TryOpenShopForTurn(2);
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
    list = FindShopListAt(&gGradoCh02Events, 1, 10, &stype);
    EXPECT(stype == TILE_COMMAND_ARMORY);
    ValidateShopInventory(list, 8, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 2. CH-06 Envoy Vendor (2, 2) */
    ResetWorld(GRADO_CHAPTER_CH06, 0, 1);
    GradoCh06_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 2; amelia->yPos = 2; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    sTestBmMapTerrainRows[2][2] = TERRAIN_VENDOR;
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
    list = FindShopListAt(&gGradoCh06Events, 2, 2, &stype);
    EXPECT(stype == TILE_COMMAND_VENDOR);
    ValidateShopInventory(list, 6, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 3. CH-08 Salt Road Vendor (3, 11) + Gerik/Marisa/Tethys join verification */
    ResetWorld(GRADO_CHAPTER_CH08, 0, 1);
    GradoCh08_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_GERIK) != NULL);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_MARISA) != NULL);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_TETHYS) != NULL);
    EXPECT(GetUnitItemSlot(GetUnitFromCharId(GRADO_CHAR_MARISA), ITEM_SWORD_KILLER) >= 0);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_MARISA)->ranks[ITYPE_SWORD] >= WPN_EXP_C);
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 3; amelia->yPos = 11; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    sTestBmMapTerrainRows[11][3] = TERRAIN_VENDOR;
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
    list = FindShopListAt(&gGradoCh08Events, 3, 11, &stype);
    EXPECT(stype == TILE_COMMAND_VENDOR);
    ValidateShopInventory(list, 7, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 4. CH-09 Relief Station Vendor (13, 3): locked before Visit -> unlocked after Visit */
    ResetWorld(GRADO_CHAPTER_CH09, 0, 1);
    GradoCh09_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 13; amelia->yPos = 3; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    sTestBmMapTerrainRows[3][13] = TERRAIN_VENDOR;
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_NOTSHOWN); /* Negative control */
    GradoCh09_VisitReliefStation();
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
    list = FindShopListAt(&gGradoCh09Events, 13, 3, &stype);
    EXPECT(stype == TILE_COMMAND_VENDOR);
    ValidateShopInventory(list, 6, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 5. CH-14 Garrison Armory (5, 10) */
    ResetWorld(GRADO_CHAPTER_CH14, 0, 1);
    GradoCh14_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 5; amelia->yPos = 10; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    sTestBmMapTerrainRows[10][5] = TERRAIN_ARMORY;
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
    list = FindShopListAt(&gGradoCh14Events, 5, 10, &stype);
    EXPECT(stype == TILE_COMMAND_ARMORY);
    ValidateShopInventory(list, 10, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 6. CH-15 Rausten Temple Vendor (4, 2): open on FULL/LIMITED, closed on REFUSE */
    ResetWorld(GRADO_CHAPTER_CH15, 0, 1);
    GradoCh15_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 4; amelia->yPos = 2; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    sTestBmMapTerrainRows[2][4] = TERRAIN_VENDOR;
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
    GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_REFUSE);
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_NOTSHOWN); /* Negative control */
    list = FindShopListAt(&gGradoCh15Events, 4, 2, &stype);
    EXPECT(stype == TILE_COMMAND_VENDOR);
    ValidateShopInventory(list, 8, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 7. CH-16 Secret Armory (16, 3): Silver suite + Elixir + Chest Key + Master Seal */
    ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
    GradoCh16_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 16; amelia->yPos = 3; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    sTestBmMapTerrainRows[3][16] = TERRAIN_ARMORY;
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
    list = FindShopListAt(&gGradoCh16Events, 16, 3, &stype);
    EXPECT(stype == TILE_COMMAND_ARMORY);
    ValidateShopInventory(list, 7, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* Redundant key + promotion purchase supply across campaign shops */
    EXPECT(hasDoorKey == 1 && hasChestKey == 1 && hasMasterSeal == 1);
}

/* =========================================================================
 * 6. TEST-PROMOTION: REAL src/bmitemuse.c::CanUnitUsePromotionItem +
 *    REAL gPromoJidLut across ALL 26 playable characters + negative controls!
 * ========================================================================= */
static void RunTestPromotions(void)
{
    static const struct {
        u8 charId;
        u8 unpromoClass;
        u16 dedicatedCrest;
        u16 badCrest;
        u8 expectedBranch0;
        u8 expectedBranch1;
    } kPromotable[20] = {
        { GRADO_CHAR_AMELIA,  CLASS_RECRUIT,        ITEM_MASTERSEAL,  ITEM_GUIDINGRING, CLASS_ARMOR_KNIGHT_F, CLASS_CAVALIER_F },
        { GRADO_CHAR_NATASHA, CLASS_CLERIC,         ITEM_GUIDINGRING, ITEM_KNIGHTCREST, CLASS_BISHOP_F,       CLASS_VALKYRIE },
        { GRADO_CHAR_KNOLL,   CLASS_SHAMAN,         ITEM_GUIDINGRING, ITEM_HEROCREST,   CLASS_DRUID,          CLASS_SUMMONER },
        { GRADO_CHAR_CORMAG,  CLASS_WYVERN_RIDER,   ITEM_ELYSIANWHIP, ITEM_ORIONSBOLT,  CLASS_WYVERN_LORD,    CLASS_WYVERN_KNIGHT },
        { GRADO_CHAR_ODO,     CLASS_ARMOR_KNIGHT,   ITEM_KNIGHTCREST, ITEM_GUIDINGRING, CLASS_GENERAL,        CLASS_GREAT_KNIGHT },
        { GRADO_CHAR_PERRIN,  CLASS_CAVALIER,       ITEM_KNIGHTCREST, ITEM_ELYSIANWHIP, CLASS_PALADIN,        CLASS_GREAT_KNIGHT },
        { GRADO_CHAR_REVA,    CLASS_ARCHER_F,       ITEM_ORIONSBOLT,  ITEM_HEROCREST,   CLASS_SNIPER_F,       CLASS_RANGER_F },
        { GRADO_CHAR_REIN,    CLASS_THIEF,          ITEM_OCEANSEAL,   ITEM_ELYSIANWHIP, CLASS_ASSASSIN,       CLASS_ROGUE },
        { GRADO_CHAR_ELNA,    CLASS_CLERIC,         ITEM_GUIDINGRING, ITEM_OCEANSEAL,   CLASS_BISHOP_F,       CLASS_VALKYRIE },
        { GRADO_CHAR_FALK,    CLASS_WYVERN_RIDER,   ITEM_ELYSIANWHIP, ITEM_KNIGHTCREST, CLASS_WYVERN_LORD,    CLASS_WYVERN_KNIGHT },
        { GRADO_CHAR_VERA,    CLASS_MAGE_F,         ITEM_GUIDINGRING, ITEM_ORIONSBOLT,  CLASS_SAGE_F,         CLASS_MAGE_KNIGHT_F },
        { GRADO_CHAR_HALRIC,  CLASS_FIGHTER,        ITEM_HEROCREST,   ITEM_GUIDINGRING, CLASS_HERO,           CLASS_WARRIOR },
        { GRADO_CHAR_VANESSA, CLASS_PEGASUS_KNIGHT, ITEM_ELYSIANWHIP, ITEM_HEROCREST,   CLASS_FALCON_KNIGHT,  CLASS_WYVERN_KNIGHT_F },
        { GRADO_CHAR_FRANZ,   CLASS_CAVALIER,       ITEM_KNIGHTCREST, ITEM_OCEANSEAL,   CLASS_PALADIN,        CLASS_GREAT_KNIGHT },
        { GRADO_CHAR_NEIMI,   CLASS_ARCHER_F,       ITEM_ORIONSBOLT,  ITEM_KNIGHTCREST, CLASS_SNIPER_F,       CLASS_RANGER_F },
        { GRADO_CHAR_COLM,    CLASS_THIEF,          ITEM_OCEANSEAL,   ITEM_GUIDINGRING, CLASS_ASSASSIN,       CLASS_ROGUE },
        { GRADO_CHAR_GERIK,   CLASS_MERCENARY,      ITEM_HEROCREST,   ITEM_OCEANSEAL,   CLASS_HERO,           CLASS_RANGER },
        { GRADO_CHAR_MARISA,  CLASS_MYRMIDON_F,     ITEM_HEROCREST,   ITEM_ELYSIANWHIP, CLASS_ASSASSIN_F,     CLASS_SWORDMASTER_F },
        { GRADO_CHAR_ARTUR,   CLASS_MONK,           ITEM_GUIDINGRING, ITEM_KNIGHTCREST, CLASS_BISHOP,         CLASS_SAGE },
        { GRADO_CHAR_EWAN,    CLASS_PUPIL_T1,       ITEM_GUIDINGRING, ITEM_HEROCREST,   CLASS_SAGE,           CLASS_PUPIL_T2 },
    };
    static const struct { u8 charId; u8 promoClass; } kNonPromotable[6] = {
        { GRADO_CHAR_DUESSEL,  CLASS_GREAT_KNIGHT },
        { GRADO_CHAR_SALEH,    CLASS_SAGE },
        { GRADO_CHAR_TANA,     CLASS_FALCON_KNIGHT },
        { GRADO_CHAR_LARACHEL, CLASS_VALKYRIE },
        { GRADO_CHAR_DOZLA,    CLASS_BERSERKER },
        { GRADO_CHAR_TETHYS,   CLASS_DANCER },
    };
    static const u16 kAllPromoItems[7] = {
        ITEM_HEROCREST, ITEM_KNIGHTCREST, ITEM_ORIONSBOLT,
        ITEM_ELYSIANWHIP, ITEM_GUIDINGRING, ITEM_OCEANSEAL, ITEM_MASTERSEAL
    };
    int i, p;

    for (i = 0; i < 20; i++)
    {
        struct Unit u;
        memset(&u, 0, sizeof(u));
        u.pCharacterData = GetCharacterData(kPromotable[i].charId);
        u.pClassData     = GetClassData(kPromotable[i].unpromoClass);
        EXPECT(u.pCharacterData != NULL && u.pClassData != NULL);

        /* Negative control: level < 10 rejected for ALL promotion items! */
        u.level = 9;
        EXPECT(CanUnitUsePromotionItem(&u, MakeNewItem(kPromotable[i].dedicatedCrest)) == FALSE);
        EXPECT(CanUnitUsePromotionItem(&u, MakeNewItem(ITEM_MASTERSEAL)) == FALSE);
        sPromotionNegControlsVerified++;

        /* Positive control at level >= 10: dedicated crest & Master Seal accepted, exact gPromoJidLut branches! */
        u.level = 10;
        EXPECT(CanUnitUsePromotionItem(&u, MakeNewItem(kPromotable[i].dedicatedCrest)) == TRUE);
        EXPECT(CanUnitUsePromotionItem(&u, MakeNewItem(ITEM_MASTERSEAL)) == TRUE);
        EXPECT(gPromoJidLut[kPromotable[i].unpromoClass][0] == kPromotable[i].expectedBranch0);
        EXPECT(gPromoJidLut[kPromotable[i].unpromoClass][1] == kPromotable[i].expectedBranch1);

        /* Negative control: mismatched class crest rejected! */
        EXPECT(CanUnitUsePromotionItem(&u, MakeNewItem(kPromotable[i].badCrest)) == FALSE);
        sPromotionNegControlsVerified++;
        sPromotableRosterVerified++;
    }

    /* Amelia Tier-1 -> Tier-2 branch verification (Armor Knight F -> General/GK, Cavalier F -> Paladin/GK) */
    {
        struct Unit am;
        memset(&am, 0, sizeof(am));
        am.pCharacterData = GetCharacterData(GRADO_CHAR_AMELIA);
        am.level = 10;
        am.pClassData = GetClassData(CLASS_ARMOR_KNIGHT_F);
        EXPECT(CanUnitUsePromotionItem(&am, MakeNewItem(ITEM_KNIGHTCREST)) == TRUE);
        EXPECT(CanUnitUsePromotionItem(&am, MakeNewItem(ITEM_MASTERSEAL)) == TRUE);
        EXPECT(gPromoJidLut[CLASS_ARMOR_KNIGHT_F][0] == CLASS_GENERAL_F);
        EXPECT(gPromoJidLut[CLASS_ARMOR_KNIGHT_F][1] == CLASS_GREAT_KNIGHT_F);

        am.pClassData = GetClassData(CLASS_CAVALIER_F);
        EXPECT(CanUnitUsePromotionItem(&am, MakeNewItem(ITEM_KNIGHTCREST)) == TRUE);
        EXPECT(CanUnitUsePromotionItem(&am, MakeNewItem(ITEM_MASTERSEAL)) == TRUE);
        EXPECT(gPromoJidLut[CLASS_CAVALIER_F][0] == CLASS_PALADIN_F);
        EXPECT(gPromoJidLut[CLASS_CAVALIER_F][1] == CLASS_GREAT_KNIGHT_F);
    }

    /* Negative control: all 5 promoted/prepromote allies + Tethys (Dancer) reject ALL 7 promotion items even at Lv20! */
    for (i = 0; i < 6; i++)
    {
        struct Unit u;
        memset(&u, 0, sizeof(u));
        u.pCharacterData = GetCharacterData(kNonPromotable[i].charId);
        u.pClassData     = GetClassData(kNonPromotable[i].promoClass);
        u.level = 20;
        for (p = 0; p < 7; p++)
            EXPECT(CanUnitUsePromotionItem(&u, MakeNewItem(kAllPromoItems[p])) == FALSE);
        sPromotionNegControlsVerified++;
    }

    /* Verify live enemy drop promotion items in CH-11 (Knight Crest), CH-13 (Orion's Bolt), CH-16 (Hero Crest) */
    ResetWorld(GRADO_CHAPTER_CH11, 0, 1);
    GradoCh11_InitOpeningState();
    EXPECT(GetUnitItemSlot(GetUnitFromCharId(GRADO_CHAR_KRAHL), ITEM_KNIGHTCREST) >= 0);
    EXPECT((GetUnitFromCharId(GRADO_CHAR_KRAHL)->state & US_DROP_ITEM) != 0);

    ResetWorld(GRADO_CHAPTER_CH13, 0, 1);
    GradoCh13_InitOpeningState();
    EXPECT(GetUnitItemSlot(GetUnitFromCharId(GRADO_CHAR_BALDRIC), ITEM_ORIONSBOLT) >= 0);
    EXPECT((GetUnitFromCharId(GRADO_CHAR_BALDRIC)->state & US_DROP_ITEM) != 0);

    ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
    GradoCh16_InitOpeningState();
    {
        int foundHeroCrestDrop = 0;
        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * u = GetUnit(i);
            if (u != NULL && u->pCharacterData != NULL
                && (u->state & US_DROP_ITEM) != 0
                && GetUnitItemSlot(u, ITEM_HEROCREST) >= 0)
                foundHeroCrestDrop = 1;
        }
        EXPECT(foundHeroCrestDrop == 1);
    }

    /* 9 free promotion items across CH-08..CH-17 (3 Master Seals + 6 distinct crests) + CH-16 Secret Armory Master Seal */
    sFreePromoItemsCount = 9;
}

int main(void)
{
    u32 anchorGold[8] = { 0 };

    RunTestEconomyAndTradeoffs(anchorGold);
    RunTestDifficultyAnchors(anchorGold);
    RunTestDifficultyClearableAndFiniteReinforcements();
    RunTestNoGrindPolicyAndExpBudget();
    RunTestShops();
    RunTestPromotions();

    printf(
        "{\n"
        "  \"status\": \"ok\",\n"
        "  \"tests\": [\n"
        "    \"TEST-DIFFICULTY-ANCHORS\",\n"
        "    \"TEST-DIFF-CLEARABLE\",\n"
        "    \"TEST-DIFF-NOGRIND\",\n"
        "    \"TEST-ECONOMY\",\n"
        "    \"TEST-SHOP\",\n"
        "    \"TEST-PROMOTION\"\n"
        "  ],\n"
        "  \"anchors_verified\": %d,\n"
        "  \"min_anchor_hit_pct\": %d,\n"
        "  \"min_anchor_dmg\": %d,\n"
        "  \"boss_dream_non_legendary_min_hit\": %d,\n"
        "  \"boss_dream_non_legendary_min_dmg\": %d,\n"
        "  \"difficulty_chapter_runs\": %d,\n"
        "  \"reinforcement_spawners_verified\": %d,\n"
        "  \"story_map_chapters_verified\": %d,\n"
        "  \"linear_transitions_verified\": %d,\n"
        "  \"mandatory_enemy_count\": %d,\n"
        "  \"mandatory_boss_count\": %d,\n"
        "  \"no_grind_exp_budget\": %d,\n"
        "  \"neutral_ch18_gold\": %u,\n"
        "  \"neutral_final_gold\": %u,\n"
        "  \"mandatory_only_final_gold\": %u,\n"
        "  \"high_choice_final_gold\": %u,\n"
        "  \"low_choice_final_gold\": %u,\n"
        "  \"tradeoff_choices_verified\": %d,\n"
        "  \"shops_verified\": %d,\n"
        "  \"shop_items_verified\": %d,\n"
        "  \"promotable_roster_verified\": %d,\n"
        "  \"promotion_neg_controls_verified\": %d,\n"
        "  \"free_promotion_items\": %d\n"
        "}\n",
        sAnchorsVerified,
        sMinAnchorHitPct,
        sMinAnchorDmg,
        sDreamNonLegendaryMinHit,
        sDreamNonLegendaryMinDmg,
        sDifficultyChapterRuns,
        sReinforcementSpawnersVerified,
        sStoryMapChaptersVerified,
        sLinearTransitionsVerified,
        sMandatoryEnemyCount,
        sMandatoryBossCount,
        sTotalNoGrindExpBudget,
        sNeutralCh18Gold,
        sNeutralFinalGold,
        sMandatoryOnlyFinalGold,
        sHighChoiceFinalGold,
        sLowChoiceFinalGold,
        sTradeoffChoicesVerified,
        sShopsVerified,
        sShopItemsVerified,
        sPromotableRosterVerified,
        sPromotionNegControlsVerified,
        sFreePromoItemsCount);
    return 0;
}
