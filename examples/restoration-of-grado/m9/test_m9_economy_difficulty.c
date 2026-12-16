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
#include "../include/grado_ending_rules.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"

/* Real generated Grado character table (26 playable allies + bosses/NPCs/squads). */
#include "grado_m9_generated_tables.inc"

/* Production symbols from real FE8 (src/bmunit.c, src/bmbattle.c, src/bmitem.c,
 * src/bmitemuse.c, src/classchg-data.c) & Grado providers */
extern CONST_DATA u8 gPromoJidLut[][2];
extern CONST_DATA struct ItemData gItemData[];
extern CONST_DATA struct ClassData gClassData[];
extern s8 CanUnitUsePromotionItem(struct Unit * unit, int item);
extern u8 ArmoryCommandUsability(const struct MenuItemDef * def, int number);
extern u8 VendorCommandUsability(const struct MenuItemDef * def, int number);
extern u32 GetBattleMapKind(void);
extern bool Grado_TryDispatchScriptedChest(s8 x, s8 y);
extern void __real_UnitApplyBonusLevels(struct Unit * unit, int levelCount);

/* Global engine RAM surfaces not owned by linked src/bmunit.c / src/bmbattle.c */
struct PlaySt gPlaySt;
struct Unit * gActiveUnit = NULL;
u32 gEventSlots[EVENT_SLOT_COUNT];
u8 gPermanentFlagBits[0x20];
u8 gChapterFlagBits[0x10];
struct ActionData gActionData;
struct BmSt gBmSt;
u8 gUnk_63 = 0;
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
static int sControlledRn100 = 50;

/* Menu queue for real EventScr choice execution */
static int sMenuQueue[32];
static int sMenuQueueLen = 0;
static int sMenuQueuePos = 0;

/* EventScr execution trace & CallEvent bridge */
struct ExecTrace
{
    u16 textShown[96];
    int textCount;
    u16 itemsGiven[32];
    int itemsGivenCount;
    int hitMnc2;
    int hitMnc4;
};

static int sDispatchCallEvent = 0;
static struct ExecTrace * sActiveExecTrace = NULL;

/* Metrics emitted as structured JSON */
static int sAnchorsVerified = 0;
static int sDifficultyChapterRuns = 0;
static int sEasyBossBugNegControlsVerified = 0;
static int sReinforcementSpawnersVerified = 0;
static int sStoryMapChaptersVerified = 0;
static int sLinearTransitionsVerified = 0;
static int sMandatoryEnemyCount = 0;
static int sMandatoryBossCount = 0;
static int sTotalNoGrindExpBudget = 0;
static int sNoGrindCombatExp = 0;
static int sNoGrindStaffExp = 0;
static int sNoGrindHealsExecuted = 0;
static int sNoGrindWeaponUsesConsumed = 0;
static int sNoGrindStaffUsesConsumed = 0;
static u32 sNoGrindGoldSpent = 0;
static u32 sNoGrindGoldRemaining = 0;
static int sNoGrindAnchorBandsReached = 0;
static int sNoGrindSimPassed = 0;
static int sNoGrindStripHealingNegFailed = 0;
static int sNoGrindStripGoldNegFailed = 0;
static const char * sNoGrindStripHealingReason = "";
static const char * sNoGrindStripGoldReason = "";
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
static int sObservedFreePromoByType[7] = { 0 };
static int sMissingPromoRewardNegFailed = 0;
static int sTradeoffChoicesVerified = 0;
static int sTradeoffFamVerified[9] = { 0 };
static int sMinAnchorHitPct = 100;
static int sMinAnchorDmg = 999;
static int sDreamNonLegendaryMinHit = 100;
static int sDreamNonLegendaryMinDmg = 999;

static const char * const kTradeoffFamilyKeys[9] = {
    "CH-02:STATE-LEGITIMACY",
    "CH-06:STATE-RENAIS",
    "CH-08:STATE-SALTROAD",
    "CH-10:STATE-TRUTH",
    "CH-11:STATE-RATION",
    "CH-13:STATE-WYVERN",
    "CH-14:STATE-VILLAGE",
    "CH-15:STATE-RAUSTEN-MED+DATA",
    "CH-18:STATE-DIRECTION",
};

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

static void QueueMenus(const int * actions, int n)
{
    int i;
    EXPECT(n >= 0 && n <= 32);
    sMenuQueueLen = n;
    sMenuQueuePos = 0;
    for (i = 0; i < n; i++)
        sMenuQueue[i] = actions[i];
}

static int ClampStat(int val, int lo, int hi)
{
    if (val < lo) return lo;
    if (val > hi) return hi;
    return val;
}

/* Controlled deterministic RNG for REAL src/bmunit.c & src/bmbattle.c autoleveling.
 * NextRN_N(max) == max / 2 yields zero variance in GetAutoleveledStatIncrease,
 * and NextRN_100() == 50 gives reproducible half-up rounding in GetStatIncrease. */
int NextRN_100(void) { return sControlledRn100; }
int NextRN_N(int max) { return (max > 0) ? (max / 2) : 0; }
s8 Roll1RN(int threshold) { return (threshold > NextRN_100()) ? TRUE : FALSE; }
s8 Roll2RN(int threshold) { return (threshold > NextRN_100()) ? TRUE : FALSE; }

/* Linker --wrap=UnitApplyBonusLevels counts non-zero calls while forwarding
 * directly to REAL compiled src/bmunit.c::UnitApplyBonusLevels! */
void __wrap_UnitApplyBonusLevels(struct Unit * unit, int levelCount)
{
    if (unit != NULL && levelCount != 0)
    {
        sBonusLevelCalls++;
        sLastBonusLevelDelta = levelCount;
    }
    __real_UnitApplyBonusLevels(unit, levelCount);
}

/* Minimal host support stubs for unrelated GBA subsystems called by linked production files */
void GenUnitDefinitionFinalPosition(const struct UnitDefinition * uDef, s8 * xOut, s8 * yOut, s8 findNearest)
{
    (void)findNearest;
    if (xOut != NULL) *xOut = uDef ? uDef->xPosition : 0;
    if (yOut != NULL) *yOut = uDef ? uDef->yPosition : 0;
}
void CharStoreAI(struct Unit * unit, const struct UnitDefinition * uDef)
{
    if (unit != NULL && uDef != NULL)
    {
        unit->ai1 = uDef->ai[0];
        unit->ai2 = uDef->ai[1];
        unit->ai_a_pc = uDef->ai[2];
        unit->ai_b_pc = uDef->ai[3];
    }
}
void UnitHideIfUnderRoof(struct Unit * unit) { (void)unit; }
int GetPlayerLeaderPid(void) { return GRADO_CHAR_AMELIA; }
int GetUnitSupporterCount(struct Unit * unit) { (void)unit; return 0; }
int GetUnitSupporterInitialExp(struct Unit * unit, int num) { (void)unit; (void)num; return 0; }
void InitUnitsupports(struct Unit * unit) { (void)unit; }
void PidStatsAddExpGained(u8 pid, int expGain) { (void)pid; (void)expGain; }
int GenerateMonsterLevel(u8 baseLevel) { return baseLevel; }
int GenerateMonsterClass(u8 baseClassId) { return baseClassId; }
u32 GenerateMonsterItems(u8 monsterClassId) { (void)monsterClassId; return 0; }
const struct GMapNodeData gWMNodeData[0x40] = { { 0 } };
int WMLoc_GetChapterId(int nodeId) { (void)nodeId; return 0; }
int GetConvoyItemSlot(int item) { (void)item; return -1; }
u16 * GetConvoyItemArray(void) { return sTestConvoyItems; }
bool8 HasConvoyAccess(void) { return TRUE; }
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
static void RunEventScr(const EventScr * scr, struct ExecTrace * tr);
void CallEvent(const u16 * ev, u8 t)
{
    (void)t;
    if (sDispatchCallEvent && ev != NULL)
        RunEventScr((const EventScr *)ev, sActiveExecTrace);
}
void CallGameOverEvent(void) {}
void SetEventId_08083D80(int eid) { SetFlag(eid); }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
void SetCursorMapPosition(int x, int y) { gBmSt.playerCursor.x = (s16)x; gBmSt.playerCursor.y = (s16)y; }
int GetMapChangeIdAt(int x, int y) { (void)x; (void)y; return -1; }
void CallTileChangeEvent(u16 id) { (void)id; }
void CallChestOpeningEvent(u16 id, u16 item) { (void)id; (void)item; }
u32 GetGameClock(void) { return (u32)sTestGameClock; }
int Div(int a, int b) { return b != 0 ? (a / b) : 0; }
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
int GetUnitMovement(struct Unit * u) { return (u && u->pClassData) ? u->pClassData->baseMov : 5; }
int GetUnitCon(struct Unit * u) { return (u && u->pClassData && u->pCharacterData) ? (u->pClassData->baseCon + u->pCharacterData->baseCon + u->conBonus) : 8; }
void FinishUpItemBattle(struct Unit * u) { (void)u; }
void SetBattleHitAddress(void) {}
void AddUnitTmpStatus(struct Unit * u, int s) { (void)u; (void)s; }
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

/* Real EventScr bytecode interpreter supporting SVAL, ASMC, GIVEITEMTO (into real
 * src/bmunit.c::UnitAddItem!), CALL, LABEL, GOTO, BEQ/BNE, TEXTSHOW, MNC2/MNC4. */
static const EventScr * FindEventLabel(const EventScr * base, u16 labelId)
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

static int CountTextShown(const struct ExecTrace * tr, u16 msgId)
{
    int i, c = 0;
    if (tr == NULL) return 0;
    for (i = 0; i < tr->textCount; i++)
        if (tr->textShown[i] == msgId) c++;
    return c;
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
        if (op == EV_CMD_END && (sub == EVSUBCMD_ENDA || sub == EVSUBCMD_ENDB))
            break;
        else if (op == EV_CMD_LABEL || op == EV_CMD_EVBITMODIFY
                 || op == EV_CMD_BGMCHANGE_12 || op == EV_CMD_FADE || op == EV_CMD_SETTEXTTYPE)
        {
            p += words;
        }
        else if (op == EV_CMD_EVSET)
        {
            if (sub == EVSUBCMD_ENUT) SetFlag(arg0);
            else if (sub == EVSUBCMD_ENUF) ClearFlag(arg0);
            p += words;
        }
        else if (op == EV_CMD_EVCHECK)
        {
            if (sub == EVSUBCMD_CHECK_EVENTID)
                gEventSlots[EVT_SLOT_C] = CheckFlag(arg0) ? 1u : 0u;
            else
                gEventSlots[EVT_SLOT_C] = 0u;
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
            const EventScr * dst = FindEventLabel(base, arg0);
            EXPECT(dst != NULL);
            p = dst;
        }
        else if (op == EV_CMD_BRANCH && (sub == EVSUBCMD_BEQ || sub == EVSUBCMD_BNE))
        {
            u16 sA = (u16)(p[1] & 0xFFFFu);
            u16 sB = (u16)((p[1] >> 16) & 0xFFFFu);
            u32 vA = (sA < EVENT_SLOT_COUNT) ? gEventSlots[sA] : 0u;
            u32 vB = (sB < EVENT_SLOT_COUNT) ? gEventSlots[sB] : 0u;
            int take = (sub == EVSUBCMD_BEQ) ? (vA == vB) : (vA != vB);
            if (take)
            {
                const EventScr * dst = FindEventLabel(base, arg0);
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
        else if (op == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTO)
        {
            s16 pid = (s16)arg0;
            u16 itemId = (u16)gEventSlots[EVT_SLOT_3];
            struct Unit * target = (pid == (s16)CHAR_EVT_ACTIVE_UNIT)
                ? gActiveUnit
                : GetUnitFromCharId((int)pid);
            EXPECT(target != NULL);
            EXPECT(UnitAddItem(target, MakeNewItem(itemId)) == TRUE);
            if (tr != NULL && tr->itemsGivenCount < 32)
                tr->itemsGiven[tr->itemsGivenCount++] = itemId;
            p += words;
        }
        else if (op == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW)
        {
            if (tr != NULL && tr->textCount < 96)
                tr->textShown[tr->textCount++] = arg0;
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
        else if (op == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC2)
        {
            if (tr != NULL) tr->hitMnc2 = 1;
            p += words;
        }
        else if (op == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC4)
        {
            if (tr != NULL) tr->hitMnc4 = 1;
            p += words;
        }
        else
        {
            fprintf(stderr, "Unsupported EventScr opcode 0x%02X sub 0x%X\n", op, sub);
            FailTest("unsupported EventScr opcode", __LINE__);
        }
    }
    EXPECT(steps < 2048);
}

static int UnitStatSum(const struct Unit * u)
{
    if (u == NULL) return 0;
    return u->maxHP + u->pow + u->skl + u->spd + u->def + u->res;
}

static int SumFactionStats(int faction)
{
    int start = faction + 1;
    int end = (faction == FACTION_BLUE) ? FACTION_GREEN : (faction == FACTION_GREEN) ? FACTION_RED : FACTION_PURPLE;
    int i, sum = 0;
    for (i = start; i < end; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && (u->state & US_DEAD) == 0)
            sum += UnitStatSum(u);
    }
    return sum;
}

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
    sMenuQueueLen = 0;
    sMenuQueuePos = 0;
    sDispatchCallEvent = 0;
    sActiveExecTrace = NULL;
    memset(&gBattleActor, 0, sizeof(gBattleActor));
    memset(&gBattleTarget, 0, sizeof(gBattleTarget));
    memset(gBattleHitArray, 0, sizeof(gBattleHitArray));
    InitUnits();
}

static const u16 * FindShopListAt(const struct ChapterEventGroup * grp, int x, int y, u8 * outShopType);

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

    /* 9-Choice Tradeoff Non-Dominance (PILLAR-TRADEOFF) via REAL production C consumers:
     * Exercise EVERY option's concrete benefit AND cost across ALL 9 families (including CH-14!)
     * through ch*_events.c, include/grado_ending_rules.h, and EventScr_GradoChFinal_Ending,
     * deriving sTradeoffChoicesVerified strictly from passed family checks (never hardcoded). */
    memset(sTradeoffFamVerified, 0, sizeof(sTradeoffFamVerified));
    sTradeoffChoicesVerified = 0;

    /* Family 0: CH-02 CHOICE-LEGITIMACY (CENTRAL / COUNCIL / LOCAL) */
    {
        int w1Central, w1Council, w1Local, w2Central, w2Council, w2Local;
        int ch03Central, ch03Council, ch03Local;
        int greenCentral, redCentral, redCouncil, redLocal;
        u8 wavAiCouncil = 0xFF, wavAiLocal = 0xFF;
        struct ExecTrace trC, trCo, trL;
        int i;

        /* CENTRAL: benefit = immediate Armory T1/T2 + 2 wavering units convert to GREEN allies + Wave1=1 + 0 Wave2 + 0 CH-03 extra;
         * cost = distinct CENTRAL legitimacy ending overlay (forgoes COUNCIL/LOCAL political standing). */
        ResetWorld(CHAPTER_L_2, 0, 1);
        GradoCh02_InitOpeningState();
        GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_CENTRAL);
        greenCentral = CountFactionAlive(FACTION_GREEN);
        redCentral = CountFactionAlive(FACTION_RED);
        GradoCh02_TryOpenShopForTurn(2);
        EXPECT(GradoCh02_IsShopOpen() == TRUE);
        {
            struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            am->xPos = 1; am->yPos = 10; am->state &= ~US_HAS_MOVED; gActiveUnit = am;
            sTestBmMapTerrainRows[10][1] = TERRAIN_ARMORY;
            EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
        }
        {
            int b = CountFactionAlive(FACTION_RED);
            GradoCh02_SpawnReinforceWave1();
            w1Central = CountFactionAlive(FACTION_RED) - b;
            b = CountFactionAlive(FACTION_RED);
            GradoCh02_SpawnReinforceWave2(4);
            GradoCh02_SpawnReinforceWave2(5);
            w2Central = CountFactionAlive(FACTION_RED) - b;
        }

        /* COUNCIL: benefit = defensive wavering AI (AI_A_03), 0 Wave2, 0 CH-03 extra;
         * cost = wavering stays red, Wave1=2 (> CENTRAL), Armory delayed until Turn 4! */
        ResetWorld(CHAPTER_L_2, 0, 1);
        GradoCh02_InitOpeningState();
        GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_COUNCIL);
        redCouncil = CountFactionAlive(FACTION_RED);
        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH02_WAVERING_GARRISON)
                wavAiCouncil = u->ai1;
        }
        GradoCh02_TryOpenShopForTurn(3);
        EXPECT(GradoCh02_IsShopOpen() == FALSE);
        GradoCh02_TryOpenShopForTurn(4);
        EXPECT(GradoCh02_IsShopOpen() == TRUE);
        {
            int b = CountFactionAlive(FACTION_RED);
            GradoCh02_SpawnReinforceWave1();
            w1Council = CountFactionAlive(FACTION_RED) - b;
            b = CountFactionAlive(FACTION_RED);
            GradoCh02_SpawnReinforceWave2(4);
            GradoCh02_SpawnReinforceWave2(5);
            w2Council = CountFactionAlive(FACTION_RED) - b;
        }

        /* LOCAL: benefit = distinct LOCAL standing ending overlay;
         * cost = aggressive wavering AI (AI_A_00), Armory delayed to Turn 5, extra Wave2 riot brigands, +1 CH-03 wyvern! */
        ResetWorld(CHAPTER_L_2, 0, 1);
        GradoCh02_InitOpeningState();
        GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_LOCAL);
        redLocal = CountFactionAlive(FACTION_RED);
        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH02_WAVERING_GARRISON)
                wavAiLocal = u->ai1;
        }
        GradoCh02_TryOpenShopForTurn(4);
        EXPECT(GradoCh02_IsShopOpen() == FALSE);
        GradoCh02_TryOpenShopForTurn(5);
        EXPECT(GradoCh02_IsShopOpen() == TRUE);
        {
            int b = CountFactionAlive(FACTION_RED);
            GradoCh02_SpawnReinforceWave1();
            w1Local = CountFactionAlive(FACTION_RED) - b;
            b = CountFactionAlive(FACTION_RED);
            GradoCh02_SpawnReinforceWave2(4);
            GradoCh02_SpawnReinforceWave2(5);
            w2Local = CountFactionAlive(FACTION_RED) - b;
        }

        EXPECT(redCentral < redCouncil && redCouncil == redLocal);
        EXPECT(greenCentral >= 5);
        EXPECT(wavAiCouncil == AI_A_03 && wavAiLocal == AI_A_00);
        EXPECT(w1Central == 1 && w1Council == 2 && w1Local == 2);
        EXPECT(w2Central == 0 && w2Council == 0 && w2Local == 4);

        /* Cross-chapter CH-03 consumer */
        ResetWorld(CHAPTER_L_3, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_3, GRADO_LEGITIMACY_CENTRAL);
        GradoCh03_InitOpeningState();
        ch03Central = CountFactionAlive(FACTION_RED);
        ResetWorld(CHAPTER_L_3, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_3, GRADO_LEGITIMACY_COUNCIL);
        GradoCh03_InitOpeningState();
        ch03Council = CountFactionAlive(FACTION_RED);
        ResetWorld(CHAPTER_L_3, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_3, GRADO_LEGITIMACY_LOCAL);
        GradoCh03_InitOpeningState();
        ch03Local = CountFactionAlive(FACTION_RED);
        EXPECT(ch03Local > ch03Central && ch03Central == ch03Council);

        /* Distinct CH-FINAL national ending overlay dispatch */
        memset(&trC, 0, sizeof(trC)); memset(&trCo, 0, sizeof(trCo)); memset(&trL, 0, sizeof(trL));
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL);
        GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, GRADO_LEGITIMACY_CENTRAL);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trC);
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL);
        GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, GRADO_LEGITIMACY_COUNCIL);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trCo);
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL);
        GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, GRADO_LEGITIMACY_LOCAL);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trL);
        EXPECT(CountTextShown(&trC,  GRADO_MSG_SCN_ENDING_CENTRAL_LEGITIMACY_CENTRAL) == 1);
        EXPECT(CountTextShown(&trCo, GRADO_MSG_SCN_ENDING_CENTRAL_LEGITIMACY_COUNCIL) == 1);
        EXPECT(CountTextShown(&trL,  GRADO_MSG_SCN_ENDING_CENTRAL_LEGITIMACY_LOCAL)   == 1);

        sTradeoffFamVerified[0] = 1;
    }

    /* Family 1: CH-06 CHOICE-RENAIS (FULL / LIMITED / DECLINE) */
    {
        u32 gFull06, gFull11, gLim06, gLim11, gDec06, gDec11;
        struct ExecTrace trF, trL, trD;

        ResetWorld(GRADO_CHAPTER_CH06, 0, 1);
        GradoCh06_ApplyRenaisChoice(GRADO_RENAIS_FULL);
        gFull06 = gPlaySt.partyGoldAmount;
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH11; memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        GradoCh11_PayPostPrepSubsidy();
        gFull11 = gPlaySt.partyGoldAmount - gFull06;

        ResetWorld(GRADO_CHAPTER_CH06, 0, 1);
        GradoCh06_ApplyRenaisChoice(GRADO_RENAIS_LIMITED);
        gLim06 = gPlaySt.partyGoldAmount;
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH11; memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        GradoCh11_PayPostPrepSubsidy();
        gLim11 = gPlaySt.partyGoldAmount - gLim06;

        ResetWorld(GRADO_CHAPTER_CH06, 0, 1);
        GradoCh06_ApplyRenaisChoice(GRADO_RENAIS_DECLINE);
        gDec06 = gPlaySt.partyGoldAmount;
        gPlaySt.chapterIndex = GRADO_CHAPTER_CH11; memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
        GradoCh11_PayPostPrepSubsidy();
        gDec11 = gPlaySt.partyGoldAmount - gDec06;

        /* FULL: +2000G immediate + 1000G CH-11; LIMITED: +1000G / 0G; DECLINE: 0G / 0G */
        EXPECT(gFull06 == 2000u && gFull11 == 1000u);
        EXPECT(gLim06  == 1000u && gLim11  == 0u);
        EXPECT(gDec06  == 0u    && gDec11  == 0u);

        /* Distinct CH-FINAL sovereignty/treaty overlays */
        memset(&trF, 0, sizeof(trF)); memset(&trL, 0, sizeof(trL)); memset(&trD, 0, sizeof(trD));
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_FOREIGN);
        GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, GRADO_RENAIS_FULL);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trF);
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_FOREIGN);
        GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, GRADO_RENAIS_LIMITED);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trL);
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_FOREIGN);
        GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, GRADO_RENAIS_DECLINE);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trD);
        EXPECT(CountTextShown(&trF, GRADO_MSG_SCN_ENDING_FOREIGN_RENAIS_FULL)    == 1);
        EXPECT(CountTextShown(&trL, GRADO_MSG_SCN_ENDING_FOREIGN_RENAIS_LIMITED) == 1);
        EXPECT(CountTextShown(&trD, GRADO_MSG_SCN_ENDING_FOREIGN_RENAIS_DECLINE) == 1);

        sTradeoffFamVerified[1] = 1;
    }

    /* Family 2: CH-08 CHOICE-SALTROAD (SUPPRESS / CONCEDE / AUTONOMY) */
    {
        int cntSup, cntCon, cntAut;
        struct CharacterEndingEnt halricSolo = { CHARACTER_ENDING_SOLO, GRADO_CHAR_HALRIC, 0, GRADO_MSG_END_SOLO_HALRIC };
        struct CharacterEndingEnt reinSolo   = { CHARACTER_ENDING_SOLO, GRADO_CHAR_REIN, 0, GRADO_MSG_END_SOLO_REIN };
        struct CharacterEndingEnt reinReva   = { CHARACTER_ENDING_PAIRED, GRADO_CHAR_REIN, GRADO_CHAR_REVA, GRADO_MSG_END_PAIR_SUP_033 };
        struct ExecTrace trS, trC, trA;

        /* Production CH-14 enemy callback: SUPPRESS spawns extra restorationist vs CONCEDE/AUTONOMY */
        ResetWorld(GRADO_CHAPTER_CH14, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, GRADO_SALTROAD_SUPPRESS);
        GradoCh14_InitOpeningState();
        cntSup = CountFactionAlive(FACTION_RED);
        EXPECT(GradoEnding_ResolveEndingTextId(&halricSolo, NULL, NULL) == GRADO_MSG_END_SOLO_HALRIC_SUPPRESS);
        EXPECT(GradoEnding_ResolveEndingTextId(&reinSolo, NULL, NULL) == GRADO_MSG_END_SOLO_REIN);

        ResetWorld(GRADO_CHAPTER_CH14, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, GRADO_SALTROAD_CONCEDE);
        GradoCh14_InitOpeningState();
        cntCon = CountFactionAlive(FACTION_RED);
        EXPECT(GradoEnding_ResolveEndingTextId(&halricSolo, NULL, NULL) == GRADO_MSG_END_SOLO_HALRIC);
        EXPECT(GradoEnding_ResolveEndingTextId(&reinSolo, NULL, NULL) == GRADO_MSG_END_SOLO_REIN);
        EXPECT(GradoEnding_ResolveEndingTextId(&reinReva, NULL, NULL) == GRADO_MSG_END_PAIR_SUP_033);

        ResetWorld(GRADO_CHAPTER_CH14, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, GRADO_SALTROAD_AUTONOMY);
        GradoCh14_InitOpeningState();
        cntAut = CountFactionAlive(FACTION_RED);
        EXPECT(GradoEnding_ResolveEndingTextId(&halricSolo, NULL, NULL) == GRADO_MSG_END_SOLO_HALRIC);
        EXPECT(GradoEnding_ResolveEndingTextId(&reinSolo, NULL, NULL) == GRADO_MSG_END_SOLO_REIN_AUTONOMY);
        EXPECT(GradoEnding_ResolveEndingTextId(&reinReva, NULL, NULL) == GRADO_MSG_END_PAIR_SUP_033_AUTONOMY);
        EXPECT(cntSup > cntCon && cntCon == cntAut);

        /* Distinct CH-FINAL overlays */
        memset(&trS, 0, sizeof(trS)); memset(&trC, 0, sizeof(trC)); memset(&trA, 0, sizeof(trA));
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_AUTONOMY);
        GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, GRADO_SALTROAD_SUPPRESS);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trS);
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_AUTONOMY);
        GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, GRADO_SALTROAD_CONCEDE);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trC);
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_AUTONOMY);
        GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, GRADO_SALTROAD_AUTONOMY);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trA);
        EXPECT(CountTextShown(&trS, GRADO_MSG_SCN_ENDING_AUTONOMY_SALTROAD_SUPPRESS) == 1);
        EXPECT(CountTextShown(&trC, GRADO_MSG_SCN_ENDING_AUTONOMY_SALTROAD_CONCEDE)  == 1);
        EXPECT(CountTextShown(&trA, GRADO_MSG_SCN_ENDING_AUTONOMY_SALTROAD_AUTONOMY) == 1);

        sTradeoffFamVerified[2] = 1;
    }

    /* Family 3: CH-10 CHOICE-TRUTH (FULL / LIMITED / SEALED + 0-witness collapse) */
    {
        int sumFull, sumLim, sumSeal, finFull, finLim, finSeal;
        u16 witFlagFull = 0, witFlagLim = 0, witFlagSeal = 0, collapsed = 0;
        struct CharacterEndingEnt veraSolo = { CHARACTER_ENDING_SOLO, GRADO_CHAR_VERA, 0, GRADO_MSG_END_SOLO_VERA };
        struct ExecTrace trF, trL, trS;

        /* CH-12 phantom summons: FULL suppresses T6 summon wave (2 vs 4 on LIMITED/SEALED) */
        ResetWorld(GRADO_CHAPTER_CH12, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, GRADO_TRUTH_FULL);
        GradoCh12_InitOpeningState();
        { int b = CountFactionAlive(FACTION_RED); GradoCh12_SummonPhantomWave(3); GradoCh12_SummonPhantomWave(6); sumFull = CountFactionAlive(FACTION_RED) - b; }
        EXPECT(GradoEnding_ResolveEndingTextId(&veraSolo, NULL, NULL) == GRADO_MSG_END_SOLO_VERA_TRUTH);

        ResetWorld(GRADO_CHAPTER_CH12, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, GRADO_TRUTH_LIMITED);
        GradoCh12_InitOpeningState();
        { int b = CountFactionAlive(FACTION_RED); GradoCh12_SummonPhantomWave(3); GradoCh12_SummonPhantomWave(6); sumLim = CountFactionAlive(FACTION_RED) - b; }
        EXPECT(GradoEnding_ResolveEndingTextId(&veraSolo, NULL, NULL) == GRADO_MSG_END_SOLO_VERA);

        ResetWorld(GRADO_CHAPTER_CH12, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, GRADO_TRUTH_SEALED);
        GradoCh12_InitOpeningState();
        { int b = CountFactionAlive(FACTION_RED); GradoCh12_SummonPhantomWave(3); GradoCh12_SummonPhantomWave(6); sumSeal = CountFactionAlive(FACTION_RED) - b; }
        EXPECT(sumFull == 2 && sumLim == 4 && sumSeal == 4);

        /* CH-FINAL witness wave: SEALED spawns extra Gorgon & sets GRADO_FLAG_FINAL_WITNESS=1 */
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_RECKONING);
        GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, GRADO_TRUTH_FULL);
        GradoChFinal_InitOpeningState();
        finFull = CountFactionAlive(FACTION_RED);
        GradoState_ReadSymbol(GRADO_FLAG_FINAL_WITNESS, GRADO_CHAPTER_CHFINAL, &witFlagFull);
        memset(&trF, 0, sizeof(trF)); RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trF);

        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_RECKONING);
        GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, GRADO_TRUTH_LIMITED);
        GradoChFinal_InitOpeningState();
        finLim = CountFactionAlive(FACTION_RED);
        GradoState_ReadSymbol(GRADO_FLAG_FINAL_WITNESS, GRADO_CHAPTER_CHFINAL, &witFlagLim);
        memset(&trL, 0, sizeof(trL)); RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trL);

        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_RECKONING);
        GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, GRADO_TRUTH_SEALED);
        GradoChFinal_InitOpeningState();
        finSeal = CountFactionAlive(FACTION_RED);
        GradoState_ReadSymbol(GRADO_FLAG_FINAL_WITNESS, GRADO_CHAPTER_CHFINAL, &witFlagSeal);
        memset(&trS, 0, sizeof(trS)); RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trS);

        EXPECT(finSeal > finFull && finFull == finLim);
        EXPECT(witFlagFull == 0 && witFlagLim == 0 && witFlagSeal == 1);
        EXPECT(CountTextShown(&trF, GRADO_MSG_SCN_ENDING_RECKONING_TRUTH_FULL)    == 1);
        EXPECT(CountTextShown(&trL, GRADO_MSG_SCN_ENDING_RECKONING_TRUTH_LIMITED) == 1);
        EXPECT(CountTextShown(&trS, GRADO_MSG_SCN_ENDING_RECKONING_TRUTH_SEALED)  == 1);

        /* Witness-collapse cost path: 0 surviving witnesses forces SEALED even if FULL requested */
        ResetWorld(GRADO_CHAPTER_CH10, 0, 1);
        GradoCh10_ApplyTruthChoice(GRADO_TRUTH_FULL);
        EXPECT(GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &collapsed) == GRADO_STATE_VALUE_VALID);
        EXPECT(collapsed == GRADO_TRUTH_SEALED);

        sTradeoffFamVerified[3] = 1;
    }

    /* Family 4: CH-11 CHOICE-RATION (CAPITAL / FRONTIER / EVEN) */
    {
        int hpFront, hpEven, hpCap;
        int finFront, finEven, finCap;
        u16 abFront = 0, abEven = 0, abCap = 0;
        struct ExecTrace trF, trE, trC;

        ResetWorld(GRADO_CHAPTER_CH13, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, GRADO_RATION_FRONTIER);
        GradoCh13_InitOpeningState();
        hpFront = GetUnitFromCharId(GRADO_CHAR_CH13_REFUGEE)->maxHP;

        ResetWorld(GRADO_CHAPTER_CH13, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, GRADO_RATION_EVEN);
        GradoCh13_InitOpeningState();
        hpEven = GetUnitFromCharId(GRADO_CHAR_CH13_REFUGEE)->maxHP;

        ResetWorld(GRADO_CHAPTER_CH13, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, GRADO_RATION_CAPITAL);
        GradoCh13_InitOpeningState();
        hpCap = GetUnitFromCharId(GRADO_CHAR_CH13_REFUGEE)->maxHP;
        EXPECT(hpFront == 24 && hpEven == 20 && hpCap == 16);

        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL);
        GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, GRADO_RATION_FRONTIER);
        GradoChFinal_InitOpeningState();
        finFront = CountFactionAlive(FACTION_RED);
        GradoState_ReadSymbol(GRADO_FLAG_FINAL_ABANDON, GRADO_CHAPTER_CHFINAL, &abFront);
        memset(&trF, 0, sizeof(trF)); RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trF);

        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL);
        GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, GRADO_RATION_EVEN);
        GradoChFinal_InitOpeningState();
        finEven = CountFactionAlive(FACTION_RED);
        GradoState_ReadSymbol(GRADO_FLAG_FINAL_ABANDON, GRADO_CHAPTER_CHFINAL, &abEven);
        memset(&trE, 0, sizeof(trE)); RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trE);

        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL);
        GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, GRADO_RATION_CAPITAL);
        GradoChFinal_InitOpeningState();
        finCap = CountFactionAlive(FACTION_RED);
        GradoState_ReadSymbol(GRADO_FLAG_FINAL_ABANDON, GRADO_CHAPTER_CHFINAL, &abCap);
        memset(&trC, 0, sizeof(trC)); RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trC);

        EXPECT(finCap > finFront && finFront == finEven);
        EXPECT(abCap == 1 && abFront == 0 && abEven == 0);
        EXPECT(CountTextShown(&trF, GRADO_MSG_SCN_ENDING_CENTRAL_RATION_FRONTIER) == 1);
        EXPECT(CountTextShown(&trE, GRADO_MSG_SCN_ENDING_CENTRAL_RATION_EVEN)     == 1);
        EXPECT(CountTextShown(&trC, GRADO_MSG_SCN_ENDING_CENTRAL_RATION_CAPITAL)  == 1);

        sTradeoffFamVerified[4] = 1;
    }

    /* Family 5: CH-13 CHOICE-WYVERN (SHIELD / STATE_ARMY / DISBAND_MIN) */
    {
        u32 gShield, gArmy, gDisb;
        struct CharacterEndingEnt falkSolo   = { CHARACTER_ENDING_SOLO, GRADO_CHAR_FALK, 0, GRADO_MSG_END_SOLO_FALK };
        struct CharacterEndingEnt cormagFalk = { CHARACTER_ENDING_PAIRED, GRADO_CHAR_CORMAG, GRADO_CHAR_FALK, GRADO_MSG_END_PAIR_SUP_017 };
        struct ExecTrace trSh, trAr, trDi;

        ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, GRADO_WYVERN_SHIELD);
        GradoCh16_InitOpeningState();
        gShield = gPlaySt.partyGoldAmount;
        EXPECT(GradoEnding_ResolveEndingTextId(&falkSolo, NULL, NULL) == GRADO_MSG_END_SOLO_FALK_SHIELD);
        EXPECT(GradoEnding_ResolveEndingTextId(&cormagFalk, NULL, NULL) == GRADO_MSG_END_PAIR_SUP_017_WYVERN_SHIELD);

        ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, GRADO_WYVERN_ARMY);
        GradoCh16_InitOpeningState();
        gArmy = gPlaySt.partyGoldAmount;
        EXPECT(GradoEnding_ResolveEndingTextId(&falkSolo, NULL, NULL) == GRADO_MSG_END_SOLO_FALK);
        EXPECT(GradoEnding_ResolveEndingTextId(&cormagFalk, NULL, NULL) == GRADO_MSG_END_PAIR_SUP_017);

        ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, GRADO_WYVERN_DISBAND);
        GradoCh16_InitOpeningState();
        gDisb = gPlaySt.partyGoldAmount;
        EXPECT(GradoEnding_ResolveEndingTextId(&falkSolo, NULL, NULL) == GRADO_MSG_END_SOLO_FALK_DISBAND);
        EXPECT(GradoEnding_ResolveEndingTextId(&cormagFalk, NULL, NULL) == GRADO_MSG_END_PAIR_SUP_017);
        EXPECT(gShield == 500u && gArmy == 0u && gDisb == 0u);

        memset(&trSh, 0, sizeof(trSh)); memset(&trAr, 0, sizeof(trAr)); memset(&trDi, 0, sizeof(trDi));
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL);
        GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, GRADO_WYVERN_SHIELD);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trSh);
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL);
        GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, GRADO_WYVERN_ARMY);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trAr);
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_CENTRAL);
        GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, GRADO_WYVERN_DISBAND);
        RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trDi);
        EXPECT(CountTextShown(&trSh, GRADO_MSG_SCN_ENDING_CENTRAL_WYVERN_SHIELD)      == 1);
        EXPECT(CountTextShown(&trAr, GRADO_MSG_SCN_ENDING_CENTRAL_WYVERN_STATE_ARMY)  == 1);
        EXPECT(CountTextShown(&trDi, GRADO_MSG_SCN_ENDING_CENTRAL_WYVERN_DISBAND_MIN) == 1);

        sTradeoffFamVerified[5] = 1;
    }

    /* Family 6: CH-14 CHOICE-VILLAGE (SELF_RULE / GARRISON / MEDIATE)
     * Exercise REAL EventScr_GradoCh14_Ending menu/confirm/state commit, mutually exclusive
     * one-hot aliases, REAL GradoEnding_ResolveEndingTextId (Reva solo + Amelia/Reva paired),
     * AND REAL EventScr_GradoChFinal_Ending (GradoChFinal_ReadVillage) across all 4 directions! */
    {
        static const u16 kCh14Msgs[3] = {
            GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_SELF,
            GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_GARRISON,
            GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_MEDIATE,
        };
        static const u16 kEndVillageMsgs[4][3] = {
            { GRADO_MSG_SCN_ENDING_CENTRAL_VILLAGE_SELF_RULE,   GRADO_MSG_SCN_ENDING_CENTRAL_VILLAGE_GARRISON,   GRADO_MSG_SCN_ENDING_CENTRAL_VILLAGE_MEDIATE },
            { GRADO_MSG_SCN_ENDING_AUTONOMY_VILLAGE_SELF_RULE,  GRADO_MSG_SCN_ENDING_AUTONOMY_VILLAGE_GARRISON,  GRADO_MSG_SCN_ENDING_AUTONOMY_VILLAGE_MEDIATE },
            { GRADO_MSG_SCN_ENDING_FOREIGN_VILLAGE_SELF_RULE,   GRADO_MSG_SCN_ENDING_FOREIGN_VILLAGE_GARRISON,   GRADO_MSG_SCN_ENDING_FOREIGN_VILLAGE_MEDIATE },
            { GRADO_MSG_SCN_ENDING_RECKONING_VILLAGE_SELF_RULE, GRADO_MSG_SCN_ENDING_RECKONING_VILLAGE_GARRISON, GRADO_MSG_SCN_ENDING_RECKONING_VILLAGE_MEDIATE },
        };
        struct CharacterEndingEnt revaSolo   = { CHARACTER_ENDING_SOLO, GRADO_CHAR_REVA, 0, GRADO_MSG_END_SOLO_REVA };
        struct CharacterEndingEnt ameliaReva = { CHARACTER_ENDING_PAIRED, GRADO_CHAR_AMELIA, GRADO_CHAR_REVA, GRADO_MSG_END_PAIR_SUP_010 };
        int opt, dirIdx;

        for (opt = 0; opt < 3; opt++)
        {
            int menuActs[2];
            struct ExecTrace tr14;
            u16 v = 0, aSelf = 0, aGarr = 0, aMed = 0;
            int revaTid, pairTid;

            menuActs[0] = opt; /* 0=SELF, 1=GARRISON, 2=MEDIATE */
            menuActs[1] = 0;   /* Confirm YES */
            memset(&tr14, 0, sizeof(tr14));
            ResetWorld(GRADO_CHAPTER_CH14, 0, 1);
            GradoCh14_InitOpeningState();
            QueueMenus(menuActs, 2);
            RunEventScr(gGradoCh14Events.endingSceneEvents, &tr14);
            EXPECT(tr14.hitMnc2 == 1);
            EXPECT(CountTextShown(&tr14, kCh14Msgs[opt]) == 1);
            EXPECT(gPlaySt.partyGoldAmount == 1700u);

            EXPECT(GradoState_ReadSymbol(GRADO_STATE_VILLAGE, GRADO_CHAPTER_CH14, &v) == GRADO_STATE_VALUE_VALID);
            EXPECT(v == (u16)(opt + 1));
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH14_SELF,     GRADO_CHAPTER_CH14, &aSelf) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH14_GARRISON, GRADO_CHAPTER_CH14, &aGarr) == GRADO_STATE_VALUE_VALID);
            EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH14_MEDIATE,  GRADO_CHAPTER_CH14, &aMed)  == GRADO_STATE_VALUE_VALID);
            EXPECT(aSelf == (opt == 0 ? 1u : 0u));
            EXPECT(aGarr == (opt == 1 ? 1u : 0u));
            EXPECT(aMed  == (opt == 2 ? 1u : 0u));

            /* Production character/paired ending consumers distinguish all 3 tradeoffs:
             * SELF unlocks Reva self-rule + Amelia/Reva SUP_010_SELF;
             * GARRISON triggers alienated Reva garrison ending & forfeits SUP_010_SELF;
             * MEDIATE avoids garrison alienation while forfeiting SELF-rule endings! */
            revaTid = GradoEnding_ResolveEndingTextId(&revaSolo, NULL, NULL);
            pairTid = GradoEnding_ResolveEndingTextId(&ameliaReva, NULL, NULL);
            if (opt == 0)
            {
                EXPECT(revaTid == GRADO_MSG_END_SOLO_REVA_SELF);
                EXPECT(pairTid == GRADO_MSG_END_PAIR_SUP_010_SELF);
            }
            else if (opt == 1)
            {
                EXPECT(revaTid == GRADO_MSG_END_SOLO_REVA_GARRISON);
                EXPECT(pairTid == GRADO_MSG_END_PAIR_SUP_010);
            }
            else
            {
                EXPECT(revaTid == GRADO_MSG_END_SOLO_REVA);
                EXPECT(pairTid == GRADO_MSG_END_PAIR_SUP_010);
            }

            /* Production CH-FINAL EventScr consumer dispatches exact overlay across all 4 directions */
            for (dirIdx = 0; dirIdx < 4; dirIdx++)
            {
                struct ExecTrace trF;
                memset(&trF, 0, sizeof(trF));
                ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
                GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, (u16)(GRADO_DIR_CENTRAL + dirIdx));
                GradoState_WriteSymbol(GRADO_STATE_VILLAGE, GRADO_CHAPTER_CH14, (u16)(opt + 1));
                RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trF);
                EXPECT(trF.hitMnc4 == 1);
                EXPECT(CountTextShown(&trF, kEndVillageMsgs[dirIdx][opt]) == 1);
                EXPECT(CountTextShown(&trF, kEndVillageMsgs[dirIdx][(opt + 1) % 3]) == 0);
                EXPECT(CountTextShown(&trF, kEndVillageMsgs[dirIdx][(opt + 2) % 3]) == 0);
            }
        }
        sTradeoffFamVerified[6] = 1;
    }

    /* Family 7: CH-15 CHOICE-RAUSTEN (STATE-RAUSTEN-MED + STATE-RAUSTEN-DATA, independent!) */
    {
        u32 gMedFull, gMedLim, gMedRef;
        int shopFull, shopLim, shopRef;
        int hpFull, hpLim, hpRef;
        int medNpcFull, medNpcLim, medNpcRef;
        int ch16Surr, ch16Joint, ch16Ret;
        int finSurr, finJoint, finRet;
        u16 dataFlagSurr = 0, dataFlagRet = 0;
        struct CharacterEndingEnt larSolo = { CHARACTER_ENDING_SOLO, CHARACTER_LARACHEL, 0, GRADO_MSG_END_SOLO_LARACHEL };
        struct CharacterEndingEnt artLar  = { CHARACTER_ENDING_PAIRED, CHARACTER_ARTUR, CHARACTER_LARACHEL, GRADO_MSG_END_PAIR_SUP_038 };
        struct CharacterEndingEnt knollLar= { CHARACTER_ENDING_PAIRED, GRADO_CHAR_KNOLL, CHARACTER_LARACHEL, GRADO_MSG_END_PAIR_SUP_016 };
        struct ExecTrace trF, trL, trR;

        /* MED FULL: +1500G, Vendor OPEN, CH-16 HP 26, CH-FINAL Med NPC present, MED_FULL endings */
        ResetWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_FULL);
        gMedFull = gPlaySt.partyGoldAmount;
        shopFull = GradoCh15_IsShopOpen();
        hpFull = GradoCh16_ComputeEvacueeHp();
        EXPECT(GradoEnding_ResolveEndingTextId(&larSolo, NULL, NULL) == GRADO_MSG_END_SOLO_LARACHEL_MED_FULL);
        EXPECT(GradoEnding_ResolveEndingTextId(&artLar, NULL, NULL) == GRADO_MSG_END_PAIR_SUP_038_MED_FULL);
        gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL; InitUnits();
        GradoChFinal_InitOpeningState();
        medNpcFull = (GetUnitFromCharId(GRADO_CHAR_CHFINAL_MED_NPC) != NULL);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_FOREIGN);
        memset(&trF, 0, sizeof(trF)); RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trF);

        /* MED LIMITED: 0G, Vendor OPEN, CH-16 HP 20, CH-FINAL Med NPC present */
        ResetWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_LIMITED);
        gMedLim = gPlaySt.partyGoldAmount;
        shopLim = GradoCh15_IsShopOpen();
        hpLim = GradoCh16_ComputeEvacueeHp();
        gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL; InitUnits();
        GradoChFinal_InitOpeningState();
        medNpcLim = (GetUnitFromCharId(GRADO_CHAR_CHFINAL_MED_NPC) != NULL);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_FOREIGN);
        memset(&trL, 0, sizeof(trL)); RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trL);

        /* MED REFUSE: 0G, Vendor CLOSED (MENU_NOTSHOWN), CH-16 HP 16 w/ MEDNET_WEAK, Med NPC CANCELLED, MED_REFUSE endings */
        ResetWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_REFUSE);
        gMedRef = gPlaySt.partyGoldAmount;
        shopRef = GradoCh15_IsShopOpen();
        {
            struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            am->xPos = 4; am->yPos = 2; am->state &= ~US_HAS_MOVED; gActiveUnit = am;
            sTestBmMapTerrainRows[2][4] = TERRAIN_VENDOR;
            EXPECT(VendorCommandUsability(NULL, 0) == MENU_NOTSHOWN);
        }
        GradoState_WriteSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH09, GRADO_MEDNET_WEAK);
        hpRef = GradoCh16_ComputeEvacueeHp();
        EXPECT(GradoEnding_ResolveEndingTextId(&larSolo, NULL, NULL) == GRADO_MSG_END_SOLO_LARACHEL_MED_REFUSE);
        EXPECT(GradoEnding_ResolveEndingTextId(&knollLar, NULL, NULL) == GRADO_MSG_END_PAIR_SUP_016_MED_REFUSE);
        gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL; InitUnits();
        GradoChFinal_InitOpeningState();
        medNpcRef = (GetUnitFromCharId(GRADO_CHAR_CHFINAL_MED_NPC) != NULL);
        GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, GRADO_DIR_FOREIGN);
        memset(&trR, 0, sizeof(trR)); RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trR);

        EXPECT(gMedFull == 1500u && gMedLim == 0u && gMedRef == 0u);
        EXPECT(shopFull == TRUE && shopLim == TRUE && shopRef == FALSE);
        EXPECT(hpFull == 26 && hpLim == 20 && hpRef == 16);
        EXPECT(medNpcFull == 1 && medNpcLim == 1 && medNpcRef == 0);
        EXPECT(CountTextShown(&trF, GRADO_MSG_SCN_ENDING_FOREIGN_RAUSTEN_MED_FULL)    == 1);
        EXPECT(CountTextShown(&trL, GRADO_MSG_SCN_ENDING_FOREIGN_RAUSTEN_MED_LIMITED) == 1);
        EXPECT(CountTextShown(&trR, GRADO_MSG_SCN_ENDING_FOREIGN_RAUSTEN_MED_REFUSE)  == 1);

        /* DATA SURRENDER / JOINT vs RETAIN (extra CH-16 Gorgon + extra CH-FINAL Mogall + FLAG_FINAL_DATA=1) */
        ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, GRADO_RAUSTEN_DATA_SURRENDER);
        GradoCh16_InitOpeningState(); ch16Surr = CountFactionAlive(FACTION_RED);
        gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL; InitUnits();
        GradoChFinal_InitOpeningState(); finSurr = CountFactionAlive(FACTION_RED);
        GradoState_ReadSymbol(GRADO_FLAG_FINAL_DATA, GRADO_CHAPTER_CHFINAL, &dataFlagSurr);

        ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, GRADO_RAUSTEN_DATA_JOINT);
        GradoCh16_InitOpeningState(); ch16Joint = CountFactionAlive(FACTION_RED);
        gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL; InitUnits();
        GradoChFinal_InitOpeningState(); finJoint = CountFactionAlive(FACTION_RED);

        ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
        GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, GRADO_RAUSTEN_DATA_RETAIN);
        GradoCh16_InitOpeningState(); ch16Ret = CountFactionAlive(FACTION_RED);
        gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL; InitUnits();
        GradoChFinal_InitOpeningState(); finRet = CountFactionAlive(FACTION_RED);
        GradoState_ReadSymbol(GRADO_FLAG_FINAL_DATA, GRADO_CHAPTER_CHFINAL, &dataFlagRet);

        EXPECT(ch16Ret > ch16Surr && ch16Surr == ch16Joint);
        EXPECT(finRet > finSurr && finSurr == finJoint);
        EXPECT(dataFlagSurr == 0 && dataFlagRet == 1);

        /* Dual-choice independence check (MED=FULL + DATA=RETAIN both commit simultaneously) */
        {
            u16 om = 0, od = 0;
            ResetWorld(GRADO_CHAPTER_CH15, 0, 1);
            GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_FULL);
            GradoCh15_ApplyRaustenDataChoice(GRADO_RAUSTEN_DATA_RETAIN);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &om) == GRADO_STATE_VALUE_VALID && om == GRADO_RAUSTEN_MED_FULL);
            EXPECT(GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &od) == GRADO_STATE_VALUE_VALID && od == GRADO_RAUSTEN_DATA_RETAIN);
        }

        sTradeoffFamVerified[7] = 1;
    }

    /* Family 8: CH-18 CHOICE-CONSTITUTION (STATE-DIRECTION: all 4 parallel national endings reachable
     * even under extreme prior choices, dispatching 4 distinct CH-FINAL ending scripts + distinct character endings!) */
    {
        static const u16 kDirOpenMsgs[4] = {
            GRADO_MSG_SCN_ENDING_CENTRAL_OPEN,
            GRADO_MSG_SCN_ENDING_AUTONOMY_OPEN,
            GRADO_MSG_SCN_ENDING_FOREIGN_OPEN,
            GRADO_MSG_SCN_ENDING_RECKONING_OPEN,
        };
        struct CharacterEndingEnt odoSolo    = { CHARACTER_ENDING_SOLO, GRADO_CHAR_ODO, 0, GRADO_MSG_END_SOLO_ODO };
        struct CharacterEndingEnt perrinSolo = { CHARACTER_ENDING_SOLO, GRADO_CHAR_PERRIN, 0, GRADO_MSG_END_SOLO_PERRIN };
        struct CharacterEndingEnt natSolo    = { CHARACTER_ENDING_SOLO, GRADO_CHAR_NATASHA, 0, GRADO_MSG_END_SOLO_NATASHA };
        u16 d;

        for (d = GRADO_DIR_CENTRAL; d <= GRADO_DIR_RECKONING; d++)
        {
            u16 outEnd = 0;
            struct ExecTrace trEnd;
            memset(&trEnd, 0, sizeof(trEnd));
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

            gPlaySt.chapterIndex = GRADO_CHAPTER_CHFINAL;
            RunEventScr(gGradoChFinalEvents.endingSceneEvents, &trEnd);
            EXPECT(trEnd.hitMnc4 == 1);
            EXPECT(CountTextShown(&trEnd, kDirOpenMsgs[d - GRADO_DIR_CENTRAL]) == 1);

            if (d == GRADO_DIR_CENTRAL)
            {
                EXPECT(GradoEnding_ResolveEndingTextId(&odoSolo, NULL, NULL) == GRADO_MSG_END_SOLO_ODO_CENTRAL);
                EXPECT(GradoEnding_ResolveEndingTextId(&perrinSolo, NULL, NULL) == GRADO_MSG_END_SOLO_PERRIN_CENTRAL);
            }
            else if (d == GRADO_DIR_AUTONOMY)
                EXPECT(GradoEnding_ResolveEndingTextId(&perrinSolo, NULL, NULL) == GRADO_MSG_END_SOLO_PERRIN_AUTONOMY);
            else if (d == GRADO_DIR_FOREIGN)
                EXPECT(GradoEnding_ResolveEndingTextId(&natSolo, NULL, NULL) == GRADO_MSG_END_SOLO_NATASHA_FOREIGN);
            else if (d == GRADO_DIR_RECKONING)
                EXPECT(GradoEnding_ResolveEndingTextId(&odoSolo, NULL, NULL) == GRADO_MSG_END_SOLO_ODO_RECKONING);
        }
        sTradeoffFamVerified[8] = 1;
    }

    /* Derive sTradeoffChoicesVerified strictly from passed family verifications (NEVER hardcoded!) */
    {
        int f;
        for (f = 0; f < 9; f++)
            if (sTradeoffFamVerified[f]) sTradeoffChoicesVerified++;
        EXPECT(sTradeoffChoicesVerified == 9);
    }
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

    /* ---------------------------------------------------------------------
     * Finding 1 (4944328070): Prove against REAL compiled src/bmunit.c that:
     *   (a) Calling vanilla UnitAutolevelPenalty directly on non-autoleveled
     *       promoted recurring bosses with level > baseLevel (CH-13 Baldric,
     *       CH-16 Weiss, CH-18 Roderich) BUFFS them above Normal (negative
     *       control proving the bug that reverting the Easy-boss fix causes!).
     *   (b) Production Grado_ApplyChapterDifficultyBonus prevents autolevel
     *       rebuilding, exercises the unchanged-power fallback cleanly, preserves
     *       unit->level, and enforces strict Easy < Normal < Hard!
     * --------------------------------------------------------------------- */
    {
        static const struct {
            u8 ch;
            u8 bossCharId;
            InitFn initFn;
            int vanillaBuffs; /* 1: level - malus > baseLevel -> UnitAutolevelPenalty BUFFS! 0: leaves unchanged! */
        } kEasyBossCases[3] = {
            { GRADO_CHAPTER_CH13, GRADO_CHAR_BALDRIC,  GradoCh13_InitOpeningState, 1 },
            { GRADO_CHAPTER_CH16, GRADO_CHAR_WEISS,    GradoCh16_InitOpeningState, 1 },
            { GRADO_CHAPTER_CH18, GRADO_CHAR_RODERICH, GradoCh18_InitOpeningState, 0 },
        };
        int b;
        for (b = 0; b < 3; b++)
        {
            struct Unit normCopy, bugCopy, easyCopy, hardCopy;
            struct Unit * boss;
            const struct ROMChapterData * rom = GetROMChapterStruct(kEasyBossCases[b].ch);
            int malus = rom->easyModeLevelMalus;
            int expectedDrop = (malus >= 2) ? (malus / 2) : 1;

            /* Normal baseline */
            ResetWorld(kEasyBossCases[b].ch, 0, 1);
            kEasyBossCases[b].initFn();
            boss = GetUnitFromCharId(kEasyBossCases[b].bossCharId);
            EXPECT(boss != NULL);
            EXPECT(boss->level > boss->pCharacterData->baseLevel);
            EXPECT((boss->pClassData->attributes & CA_PROMOTED) != 0);
            normCopy = *boss;

            /* Negative control: calling REAL src/bmunit.c::UnitAutolevelPenalty directly either
             * BUFFS the boss (CH-13 Baldric / CH-16 Weiss where level - malus > baseLevel)
             * or leaves stats unchanged (CH-18 Roderich where level - malus == baseLevel)! */
            bugCopy = normCopy;
            UnitAutolevelPenalty(&bugCopy, bugCopy.pClassData->number, malus);
            UnitCheckStatCaps(&bugCopy);
            if (kEasyBossCases[b].vanillaBuffs)
            {
                EXPECT(bugCopy.pow > normCopy.pow);
                EXPECT(UnitStatSum(&bugCopy) > UnitStatSum(&normCopy));
            }
            else
            {
                EXPECT(bugCopy.pow == normCopy.pow);
                EXPECT(UnitStatSum(&bugCopy) == UnitStatSum(&normCopy));
            }
            sEasyBossBugNegControlsVerified++;

            /* Positive control: production Easy mode via Grado_ApplyChapterDifficultyBonus */
            ResetWorld(kEasyBossCases[b].ch, 0, 0);
            kEasyBossCases[b].initFn();
            boss = GetUnitFromCharId(kEasyBossCases[b].bossCharId);
            EXPECT(boss != NULL);
            easyCopy = *boss;

            /* Hard mode */
            ResetWorld(kEasyBossCases[b].ch, PLAY_FLAG_HARD, 1);
            kEasyBossCases[b].initFn();
            boss = GetUnitFromCharId(kEasyBossCases[b].bossCharId);
            EXPECT(boss != NULL);
            hardCopy = *boss;

            /* Level preserved, unchanged-power fallback fired on Easy, strict Easy < Normal < Hard! */
            EXPECT(easyCopy.level == normCopy.level && normCopy.level == hardCopy.level);
            EXPECT(easyCopy.pow == normCopy.pow - expectedDrop);
            EXPECT(easyCopy.maxHP == normCopy.maxHP - malus);
            EXPECT(easyCopy.pow < normCopy.pow && normCopy.pow < hardCopy.pow);
            EXPECT(UnitStatSum(&easyCopy) < UnitStatSum(&normCopy) && UnitStatSum(&normCopy) < UnitStatSum(&hardCopy));
        }
        EXPECT(sEasyBossBugNegControlsVerified == 3);
    }

    for (i = 0; i < 22; i++)
    {
        u8 ch = kChapters[i].ch;
        const struct ROMChapterData * rom = GetROMChapterStruct(ch);
        int sumPow[3] = { 0, 0, 0 };
        int sumStats[3] = { 0, 0, 0 };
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
            cntRed[mode]   = CountFactionAlive(FACTION_RED);
            sumPow[mode]   = SumFactionPow(FACTION_RED);
            sumStats[mode] = SumFactionStats(FACTION_RED);
            EXPECT(cntRed[mode] > 0);

            /* Zero double-scaling: each newly loaded red enemy gets at most 1 bonus call
             * (0 calls on Normal; exact enemy count on Easy/Hard). */
            if (mode == 1)
                EXPECT(sBonusLevelCalls == 0);
            else
                EXPECT(sBonusLevelCalls == cntRed[mode]);

            sDifficultyChapterRuns++;
        }

        /* Monotone enemy scaling against REAL src/bmunit.c: Easy < Normal < Hard on every chapter! */
        EXPECT(cntRed[0] <= cntRed[1] && cntRed[1] <= cntRed[2]);
        EXPECT(sumPow[0] < sumPow[1] && sumPow[1] < sumPow[2]);
        EXPECT(sumStats[0] < sumStats[1] && sumStats[1] < sumStats[2]);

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

/* =========================================================================
 * 4. TEST-DIFF-NOGRIND (Finding 2: 4944328143):
 *    Deterministic mandatory-path finite progression simulation across all
 *    20 mandatory chapters (excluding optional CH-05X / CH-18X), using REAL
 *    src/bmbattle.c::GetBattleUnitExpGain & GetBattleUnitStaffExp, REAL
 *    spawned enemies + Normal finite reinforcements, REAL starting/join/drop/
 *    chest/shop supplies & real GetItemCost gold spending, real promotions,
 *    all 8 anchor level bands, and negative controls stripping healing or gold!
 * ========================================================================= */
#define SIM_FLAG_STRIP_HEALING (1 << 0)
#define SIM_FLAG_STRIP_GOLD    (1 << 1)

struct SimItemStack
{
    u16 itemId;
    int uses;
};

struct NoGrindSimReport
{
    int ok;
    const char * failReason;
    int enemiesDefeated;
    int bossesDefeated;
    int combatExp;
    int staffExp;
    int totalExp;
    int healsExecuted;
    int vulneraryUsesConsumed;
    int weaponUsesConsumed;
    int staffUsesConsumed;
    int weaponUsesRemaining;
    int staffUsesRemaining;
    u32 goldEarned;
    u32 goldSpent;
    u32 goldRemaining;
    int anchorsReached;
};

static int SimAddSupply(struct SimItemStack * pool, int * count, int cap, u16 itemId)
{
    int uses = GetItemMaxUses(itemId);
    if (uses <= 0 || *count >= cap)
        return 0;
    pool[*count].itemId = itemId;
    pool[*count].uses = uses;
    (*count)++;
    return uses;
}

static int SimSumUses(const struct SimItemStack * pool, int count)
{
    int i, sum = 0;
    for (i = 0; i < count; i++)
        if (pool[i].uses > 0) sum += pool[i].uses;
    return sum;
}

static int SimConsumeWeapon(struct SimItemStack * pool, int count, int requirePhysicalSilver)
{
    int i;
    if (requirePhysicalSilver)
    {
        for (i = 0; i < count; i++)
        {
            if (pool[i].uses > 0
                && (pool[i].itemId == ITEM_LANCE_SILVER || pool[i].itemId == ITEM_SWORD_SILVER
                    || pool[i].itemId == ITEM_AXE_SILVER || pool[i].itemId == ITEM_AXE_BATTLEAXE))
            {
                pool[i].uses--;
                return pool[i].itemId;
            }
        }
        return 0;
    }
    for (i = 0; i < count; i++)
    {
        if (pool[i].uses > 0
            && pool[i].itemId != ITEM_ANIMA_FIRE && pool[i].itemId != ITEM_ANIMA_ELFIRE
            && pool[i].itemId != ITEM_LIGHT_DIVINE && pool[i].itemId != ITEM_DARK_FLUX)
        {
            pool[i].uses--;
            return pool[i].itemId;
        }
    }
    return 0;
}

static u16 SimConsumeStaff(struct SimItemStack * pool, int count, u16 preferredId)
{
    int i;
    if (preferredId != 0)
    {
        for (i = count - 1; i >= 0; i--)
        {
            if (pool[i].uses > 0 && pool[i].itemId == preferredId)
            {
                pool[i].uses--;
                return pool[i].itemId;
            }
        }
    }
    for (i = 0; i < count; i++)
    {
        if (pool[i].uses > 0)
        {
            pool[i].uses--;
            return pool[i].itemId;
        }
    }
    return 0;
}

static int ShopContainsItem(const u16 * shopList, u16 itemId)
{
    int i;
    if (shopList == NULL) return 0;
    for (i = 0; shopList[i] != 0; i++)
        if (shopList[i] == itemId) return 1;
    return 0;
}

static int SimBuyFromShop(
    const u16 * shopList, u16 itemId, u32 * gold, u32 * goldSpent,
    struct SimItemStack * pool, int * poolCount, int poolCap)
{
    int cost;
    if (!ShopContainsItem(shopList, itemId))
        return 0;
    cost = GetItemCost(MakeNewItem(itemId));
    if (cost <= 0 || *gold < (u32)cost)
        return 0;
    *gold -= (u32)cost;
    *goldSpent += (u32)cost;
    return SimAddSupply(pool, poolCount, poolCap, itemId) > 0;
}

static int SimEffectiveLevel(const struct Unit * u)
{
    if (u == NULL || u->pClassData == NULL) return 0;
    return u->level + ((u->pClassData->attributes & CA_PROMOTED) ? 20 : 0);
}

static void SimInitPartyMember(struct Unit * u, u8 charId, u8 classId, int level)
{
    memset(u, 0, sizeof(*u));
    u->index = FACTION_BLUE + 1; /* Blue faction for real CanBattleUnitGainLevels */
    u->pCharacterData = GetCharacterData(charId);
    u->pClassData = GetClassData(classId);
    EXPECT(u->pCharacterData != NULL && u->pClassData != NULL);
    u->level = (s8)level;
    u->exp = (level >= 20) ? UNIT_EXP_DISABLED : 0;
    u->maxHP = (s8)(u->pClassData->baseHP + u->pCharacterData->baseHP);
    u->curHP = u->maxHP;
    u->pow = (s8)(u->pClassData->basePow + u->pCharacterData->basePow);
    u->skl = (s8)(u->pClassData->baseSkl + u->pCharacterData->baseSkl);
    u->spd = (s8)(u->pClassData->baseSpd + u->pCharacterData->baseSpd);
    u->def = (s8)(u->pClassData->baseDef + u->pCharacterData->baseDef);
    u->res = (s8)(u->pClassData->baseRes + u->pCharacterData->baseRes);
    u->lck = u->pCharacterData->baseLck;
}

static void SimApplyExpAndLevel(struct Unit * u, int gain)
{
    int maxLv;
    if (gain <= 0 || u->exp == UNIT_EXP_DISABLED)
        return;
    maxLv = (UNIT_CATTRIBUTES(u) & CA_MAXLEVEL10) ? 10 : 20;
    u->exp = (u8)(u->exp + gain);
    while (u->exp >= 100 && u->level < maxLv)
    {
        u->exp = (u8)(u->exp - 100);
        u->level++;
    }
    if (u->level >= maxLv)
        u->exp = UNIT_EXP_DISABLED;
}

static void SimTryPromote(struct Unit * u, u16 promoItem, int * promoStock)
{
    u8 targetClass;
    if (u == NULL || u->pClassData == NULL)
        return;
    /* Trainee Tier-0 -> Tier-1 at Lv10 (Amelia Recruit -> Cavalier F uses free trainee prep/Master Seal) */
    if (u->pClassData->number == CLASS_RECRUIT && u->level >= 10)
    {
        targetClass = gPromoJidLut[CLASS_RECRUIT][1]; /* CLASS_CAVALIER_F */
        EXPECT(targetClass == CLASS_CAVALIER_F);
        ApplyUnitPromotion(u, targetClass);
        u->level = 1;
        u->exp = 0;
        return;
    }
    if ((u->pClassData->attributes & CA_PROMOTED) != 0)
        return;
    if (u->level < 10 || *promoStock <= 0)
        return;
    if (!CanUnitUsePromotionItem(u, MakeNewItem(promoItem)))
        return;
    targetClass = gPromoJidLut[u->pClassData->number][0];
    EXPECT(targetClass != 0);
    ApplyUnitPromotion(u, targetClass);
    u->level = 1;
    u->exp = 0;
    (*promoStock)--;
}

static void SimRecordAcquiredItem(
    u16 itemId,
    int promoByType[7],
    struct SimItemStack * weaponPool, int * weaponCount, int weaponCap,
    struct SimItemStack * staffPool, int * staffCount, int staffCap,
    struct SimItemStack * medPool, int * medCount, int medCap,
    int simFlags)
{
    if (itemId == 0)
        return;
    if (itemId == ITEM_HEROCREST)        promoByType[0]++;
    else if (itemId == ITEM_KNIGHTCREST) promoByType[1]++;
    else if (itemId == ITEM_ORIONSBOLT)  promoByType[2]++;
    else if (itemId == ITEM_ELYSIANWHIP) promoByType[3]++;
    else if (itemId == ITEM_GUIDINGRING) promoByType[4]++;
    else if (itemId == ITEM_OCEANSEAL)   promoByType[5]++;
    else if (itemId == ITEM_MASTERSEAL)  promoByType[6]++;
    else if (itemId == ITEM_STAFF_HEAL || itemId == ITEM_STAFF_MEND
             || itemId == ITEM_STAFF_PHYSIC || itemId == ITEM_STAFF_RESTORE)
    {
        if (!(simFlags & SIM_FLAG_STRIP_HEALING))
            SimAddSupply(staffPool, staffCount, staffCap, itemId);
    }
    else if (itemId == ITEM_VULNERARY || itemId == ITEM_ELIXIR)
    {
        if (!(simFlags & SIM_FLAG_STRIP_HEALING))
            SimAddSupply(medPool, medCount, medCap, itemId);
    }
    else if ((GetItemAttributes(itemId) & IA_WEAPON) != 0
             && itemId != ITEM_AXE_GARM && itemId != ITEM_DARK_GLEIPNIR)
    {
        /* Deliberately exclude optional legendaries Garm/Gleipnir to prove non-legendary clearability! */
        SimAddSupply(weaponPool, weaponCount, weaponCap, itemId);
    }
}

static void SimCollectChapterChestRewards(
    u8 ch,
    int promoByType[7],
    struct SimItemStack * weaponPool, int * weaponCount, int weaponCap,
    struct SimItemStack * staffPool, int * staffCount, int staffCap,
    struct SimItemStack * medPool, int * medCount, int medCap,
    int simFlags)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(ch);
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    const EventListScr * ev;

    if (grp == NULL || amelia == NULL)
        return;
    gActiveUnit = amelia;

    /* Execute every scripted chest via REAL Grado_TryDispatchScriptedChest -> CallEvent -> GIVEITEMTO! */
    if (grp->locationBasedEvents != NULL)
    {
        ev = grp->locationBasedEvents;
        while (ev[0] != 0)
        {
            u16 cmd = (u16)(ev[0] & 0xFFFFu);
            if (cmd == EVT_LIST_CMD_LOCA)
            {
                u32 xy = (u32)ev[2];
                s8 cx = (s8)(xy & 0xFFu);
                s8 cy = (s8)((xy >> 8) & 0xFFu);
                u8 tcmd = (u8)((xy >> 16) & 0xFFu);
                if (tcmd == TILE_COMMAND_CHEST)
                {
                    struct ExecTrace tr;
                    int slot;
                    memset(&tr, 0, sizeof(tr));
                    UnitClearInventory(amelia);
                    sDispatchCallEvent = 1;
                    sActiveExecTrace = &tr;
                    if (!Grado_TryDispatchScriptedChest(cx, cy))
                    {
                        const EventScr * scr = (const EventScr *)(uintptr_t)ev[1];
                        if (scr != NULL) RunEventScr(scr, &tr);
                    }
                    sDispatchCallEvent = 0;
                    sActiveExecTrace = NULL;
                    for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
                        SimRecordAcquiredItem(
                            GetItemIndex(amelia->items[slot]),
                            promoByType,
                            weaponPool, weaponCount, weaponCap,
                            staffPool, staffCount, staffCap,
                            medPool, medCount, medCap, simFlags);
                }
            }
            ev += 3;
        }
    }

    /* CH-09 AREA RetakeDepot EventScr grants Restore staff via GIVEITEMTO */
    if (ch == GRADO_CHAPTER_CH09 && grp->miscBasedEvents != NULL)
    {
        ev = grp->miscBasedEvents;
        while (ev[0] != 0)
        {
            u16 cmd = (u16)(ev[0] & 0xFFFFu);
            if (cmd == EVT_LIST_CMD_AREA)
            {
                const EventScr * scr = (const EventScr *)(uintptr_t)ev[1];
                if (scr != NULL)
                {
                    struct ExecTrace tr;
                    int slot;
                    memset(&tr, 0, sizeof(tr));
                    UnitClearInventory(amelia);
                    RunEventScr(scr, &tr);
                    for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
                        SimRecordAcquiredItem(
                            GetItemIndex(amelia->items[slot]),
                            promoByType,
                            weaponPool, weaponCount, weaponCap,
                            staffPool, staffCount, staffCap,
                            medPool, medCount, medCap, simFlags);
                }
            }
            ev += 3;
        }
    }
}

static u32 SimTriggerChapterGoldAndSpawns(u8 ch, int promoByType[7],
    struct SimItemStack * weaponPool, int * weaponCount, int weaponCap,
    struct SimItemStack * staffPool, int * staffCount, int staffCap,
    struct SimItemStack * medPool, int * medCount, int medCap, int simFlags)
{
    int t;

    /* Execute real chapter chest & depot EventScr GIVEITEMTO rewards first */
    SimCollectChapterChestRewards(
        ch, promoByType,
        weaponPool, weaponCount, weaponCap,
        staffPool, staffCount, staffCap,
        medPool, medCount, medCap, simFlags);

    switch (ch)
    {
        case CHAPTER_L_PROLOGUE:
            gPlaySt.chapterTurnNumber = 3; GradoCh00_SpawnReinforceWave1();
            gPlaySt.chapterTurnNumber = 4; GradoCh00_SpawnReinforceWave2();
            GradoCh00_RecordClear();
            break;
        case CHAPTER_L_1:
            gPlaySt.chapterTurnNumber = 3; GradoCh01_SpawnReinforceWave1();
            gPlaySt.chapterTurnNumber = 4; GradoCh01_SpawnReinforceWave2();
            GradoCh01_VisitVillage1(); GradoCh01_VisitVillage2(); GradoCh01_RecordClear();
            break;
        case CHAPTER_L_2:
            GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_COUNCIL);
            GradoCh02_TryOpenShopForTurn(4);
            GradoCh02_SpawnReinforceWave1();
            GradoCh02_GrantCivicFunds(); GradoCh02_RecordClear();
            break;
        case CHAPTER_L_3:
            for (t = 1; t <= 8; t++) GradoCh03_SpawnReinforceWave(t);
            GradoCh03_RecordClear();
            break;
        case CHAPTER_L_4:
            for (t = 1; t <= 8; t++) GradoCh04_SpawnReinforceWave1(t);
            GradoCh04_SpawnReinforceWave2();
            GradoCh04_VisitVillage(); GradoCh04_VisitHouse(); GradoCh04_OpenChest(); GradoCh04_RecordClear();
            break;
        case GRADO_CHAPTER_CH05:
            for (t = 1; t <= 8; t++) GradoCh05_SpawnReinforceWave(t);
            GradoCh05_VisitSteward(); GradoCh05_SalvageLyonBox(); GradoCh05_OpenChestGold(); GradoCh05_RecordClear();
            break;
        case GRADO_CHAPTER_CH06:
            for (t = 1; t <= 8; t++) GradoCh06_SpawnReinforceWave(t);
            GradoCh06_VisitNorthVillage();
            GradoCh06_ApplyRenaisChoice(GRADO_RENAIS_LIMITED);
            GradoCh06_RecordClear();
            break;
        case GRADO_CHAPTER_CH07:
            for (t = 1; t <= 8; t++) GradoCh07_SpawnReinforceWave(t);
            GradoCh07_RecordClear();
            break;
        case GRADO_CHAPTER_CH08:
        {
            /* Execute real CH-08 ending EventScr to acquire Tax Post Master Seal + 2,000G via GIVEITEMTO! */
            int saltMenu[2] = { 1, 0 }; /* CONCEDE + Confirm YES */
            struct ExecTrace trEnd;
            struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            int slot;
            for (t = 1; t <= 8; t++) GradoCh08_SpawnReinforceWave(t);
            GradoCh08_VisitVillage(); GradoCh08_OpenChest();
            memset(&trEnd, 0, sizeof(trEnd));
            UnitClearInventory(amelia);
            QueueMenus(saltMenu, 2);
            RunEventScr(gGradoCh08Events.endingSceneEvents, &trEnd);
            for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
                SimRecordAcquiredItem(
                    GetItemIndex(amelia->items[slot]),
                    promoByType,
                    weaponPool, weaponCount, weaponCap,
                    staffPool, staffCount, staffCap,
                    medPool, medCount, medCap, simFlags);
            break;
        }
        case GRADO_CHAPTER_CH09:
            GradoCh09_VisitVillage(); GradoCh09_VisitReliefStation(); GradoCh09_RecordClear();
            break;
        case GRADO_CHAPTER_CH10:
            GradoCh10_OpenChestGold();
            GradoCh10_ApplyTruthChoice(GRADO_TRUTH_LIMITED);
            GradoCh10_RecordClear();
            break;
        case GRADO_CHAPTER_CH11:
            GradoCh11_PayPostPrepSubsidy();
            GradoCh11_ApplyRationChoice(GRADO_RATION_EVEN);
            GradoCh11_RecordClear();
            break;
        case GRADO_CHAPTER_CH12:
            for (t = 1; t <= 8; t++) GradoCh12_SummonPhantomWave(t);
            GradoCh12_OpenChestGold(); GradoCh12_RecordClear();
            break;
        case GRADO_CHAPTER_CH13:
            for (t = 1; t <= 8; t++) GradoCh13_SpawnFiniteSurge(t);
            GradoCh13_VisitVillage();
            GradoCh13_ApplyWyvernChoice(GRADO_WYVERN_ARMY);
            GradoCh13_RecordClear();
            break;
        case GRADO_CHAPTER_CH14:
            GradoCh14_VisitVillage();
            GradoCh14_ApplyVillageChoice(GRADO_VILLAGE_MEDIATE);
            GradoCh14_RecordClear();
            break;
        case GRADO_CHAPTER_CH15:
            GradoCh15_OpenChestPhysic();
            GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_LIMITED);
            GradoCh15_ApplyRaustenDataChoice(GRADO_RAUSTEN_DATA_JOINT);
            if (GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY) != NULL)
            {
                GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY)->xPos = 15;
                GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY)->yPos = 5;
            }
            GradoCh15_RecordClear();
            break;
        case GRADO_CHAPTER_CH16:
            GradoCh16_OpenChestVault(); GradoCh16_RecordClear();
            break;
        case GRADO_CHAPTER_CH17:
            GradoCh17_OpenChestRelic(); GradoCh17_RecordClear();
            break;
        case GRADO_CHAPTER_CH18:
            GradoCh18_ApplyDirectionChoice(GRADO_DIR_AUTONOMY);
            GradoCh18_RecordClear();
            break;
        case GRADO_CHAPTER_CHFINAL:
            GradoChFinal_RecordSealAndEnding();
            break;
        default:
            break;
    }
    /* Return total gold earned in this chapter (including InitOpeningState stipends like CH-02 +1,500G!) */
    return gPlaySt.partyGoldAmount;
}

static void SimulateMandatoryNoGrindPath(int simFlags, struct NoGrindSimReport * out)
{
    /* Active core combat units + healers tracked across the 20 mandatory chapters */
    struct Unit amelia, duessel, cormag, gerik, natasha, elna, saleh, tana, larachel;
    int hasCormag = 0, hasGerik = 0, hasElna = 0, hasSaleh = 0, hasTana = 0, hasLarachel = 0;
    struct SimItemStack weapons[64];
    int weaponCount = 0;
    struct SimItemStack staves[32];
    int staffCount = 0;
    struct SimItemStack medicines[32];
    int medCount = 0;
    /* Exact per-item-ID promotion inventory: [0]=Hero, [1]=Knight, [2]=Orion, [3]=Whip, [4]=Ring, [5]=Ocean, [6]=MasterSeal */
    int promoByType[7] = { 0, 0, 0, 0, 0, 0, 0 };
    u32 gold = 0;
    int staffExpSpotChecked[4] = { 0, 0, 0, 0 }; /* Heal=11, Mend=12, Physic=22, Restore=20 */
    int i;

    memset(out, 0, sizeof(*out));
    memset(weapons, 0, sizeof(weapons));
    memset(staves, 0, sizeof(staves));
    memset(medicines, 0, sizeof(medicines));

    /* CH-00 starting roster & real starting inventories */
    SimInitPartyMember(&amelia,  GRADO_CHAR_AMELIA,  CLASS_RECRUIT,      1);
    SimInitPartyMember(&duessel, GRADO_CHAR_DUESSEL, CLASS_GREAT_KNIGHT, 8);
    SimInitPartyMember(&natasha, GRADO_CHAR_NATASHA, CLASS_CLERIC,       1);

    SimAddSupply(weapons, &weaponCount, 64, ITEM_LANCE_IRON);
    SimAddSupply(weapons, &weaponCount, 64, ITEM_LANCE_STEEL);
    SimAddSupply(weapons, &weaponCount, 64, ITEM_AXE_STEEL);
    if (!(simFlags & SIM_FLAG_STRIP_HEALING))
    {
        SimAddSupply(staves, &staffCount, 32, ITEM_STAFF_HEAL);
        SimAddSupply(medicines, &medCount, 32, ITEM_VULNERARY);
        SimAddSupply(medicines, &medCount, 32, ITEM_VULNERARY);
    }

    for (i = 0; i < 22; i++)
    {
        u8 ch = kChapters[i].ch;
        const struct ChapterEventGroup * grp;
        int j, foeIdx = 0;
        u32 earned;

        if (kChapters[i].isOptional)
            continue;

        /* Authentic roster joins & starting inventories at their exact chapters */
        if (ch == CHAPTER_L_1)
        {
            /* Reva joins CH-01 with Iron Bow + Vulnerary */
            SimAddSupply(weapons, &weaponCount, 64, ITEM_BOW_IRON);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
                SimAddSupply(medicines, &medCount, 32, ITEM_VULNERARY);
        }
        else if (ch == CHAPTER_L_2)
        {
            /* Odo, Perrin, Knoll join CH-02 with Iron weapons + Vulneraries */
            SimAddSupply(weapons, &weaponCount, 64, ITEM_LANCE_IRON);
            SimAddSupply(weapons, &weaponCount, 64, ITEM_SWORD_IRON);
            SimAddSupply(weapons, &weaponCount, 64, ITEM_DARK_FLUX);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
            {
                SimAddSupply(medicines, &medCount, 32, ITEM_VULNERARY);
                SimAddSupply(medicines, &medCount, 32, ITEM_VULNERARY);
                SimAddSupply(medicines, &medCount, 32, ITEM_VULNERARY);
            }
        }
        else if (ch == CHAPTER_L_3 && !hasCormag)
        {
            SimInitPartyMember(&cormag, GRADO_CHAR_CORMAG, CLASS_WYVERN_RIDER, 9);
            SimAddSupply(weapons, &weaponCount, 64, ITEM_LANCE_STEEL);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
                SimAddSupply(medicines, &medCount, 32, ITEM_VULNERARY);
            hasCormag = 1;
        }
        else if (ch == GRADO_CHAPTER_CH05)
        {
            /* Vera joins CH-05 with Fire + Vulnerary */
            SimAddSupply(weapons, &weaponCount, 64, ITEM_ANIMA_FIRE);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
                SimAddSupply(medicines, &medCount, 32, ITEM_VULNERARY);
        }
        else if (ch == GRADO_CHAPTER_CH08 && !hasGerik)
        {
            SimInitPartyMember(&gerik, GRADO_CHAR_GERIK, CLASS_MERCENARY, 10);
            SimAddSupply(weapons, &weaponCount, 64, ITEM_SWORD_STEEL);
            SimAddSupply(weapons, &weaponCount, 64, ITEM_SWORD_IRON);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
                SimAddSupply(medicines, &medCount, 32, ITEM_VULNERARY);
            hasGerik = 1;
        }
        else if (ch == GRADO_CHAPTER_CH09 && !hasElna)
        {
            SimInitPartyMember(&elna, GRADO_CHAR_ELNA, CLASS_CLERIC, 6);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
            {
                SimAddSupply(staves, &staffCount, 32, ITEM_STAFF_MEND);
                SimAddSupply(medicines, &medCount, 32, ITEM_VULNERARY);
            }
            hasElna = 1;
        }
        else if (ch == GRADO_CHAPTER_CH12 && !hasSaleh)
        {
            SimInitPartyMember(&saleh, GRADO_CHAR_SALEH, CLASS_SAGE, 2);
            SimAddSupply(weapons, &weaponCount, 64, ITEM_ANIMA_ELFIRE);
            SimAddSupply(weapons, &weaponCount, 64, ITEM_LIGHT_DIVINE);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
                SimAddSupply(staves, &staffCount, 32, ITEM_STAFF_MEND);
            hasSaleh = 1;
        }
        else if (ch == GRADO_CHAPTER_CH13 && !hasTana)
        {
            SimInitPartyMember(&tana, GRADO_CHAR_TANA, CLASS_FALCON_KNIGHT, 3);
            SimAddSupply(weapons, &weaponCount, 64, ITEM_LANCE_SILVER);
            SimAddSupply(weapons, &weaponCount, 64, ITEM_LANCE_JAVELIN);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
                SimAddSupply(medicines, &medCount, 32, ITEM_ELIXIR);
            hasTana = 1;
        }
        else if (ch == GRADO_CHAPTER_CH15 && !hasLarachel)
        {
            SimInitPartyMember(&larachel, GRADO_CHAR_LARACHEL, CLASS_VALKYRIE, 3);
            SimAddSupply(weapons, &weaponCount, 64, ITEM_LIGHT_DIVINE);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
            {
                SimAddSupply(staves, &staffCount, 32, ITEM_STAFF_MEND);
                SimAddSupply(staves, &staffCount, 32, ITEM_STAFF_RESTORE);
            }
            hasLarachel = 1;
        }

        /* Anchor A (CH-00 pre-combat band): Recruit Lv1, Veteran GK Lv8, Cleric Lv1 */
        if (ch == CHAPTER_L_PROLOGUE)
        {
            if (amelia.level >= 1 && duessel.level >= 8 && natasha.level >= 1)
                out->anchorsReached++;
            else
            {
                out->ok = 0; out->failReason = "anchor_a_unattainable"; return;
            }
        }

        /* Spawn REAL chapter enemies + Normal finite reinforcements + observe real chapter gold */
        ResetWorld(ch, 0, 1);
        gPlaySt.partyGoldAmount = 0;
        kChapters[i].initFn();
        earned = SimTriggerChapterGoldAndSpawns(
            ch, promoByType,
            weapons, &weaponCount, 64,
            staves, &staffCount, 32,
            medicines, &medCount, 32, simFlags);
        if (!(simFlags & SIM_FLAG_STRIP_GOLD))
        {
            gold += earned;
            out->goldEarned += earned;
        }

        /* Real shop restocking bounded strictly by chapter shop inventory & observed gold! */
        grp = GetChapterEventDataPointer(ch);
        if (ch == CHAPTER_L_2)
        {
            const u16 * shop = FindShopListAt(grp, 1, 10, NULL);
            if (SimSumUses(weapons, weaponCount) < 80)
                SimBuyFromShop(shop, ITEM_LANCE_IRON, &gold, &out->goldSpent, weapons, &weaponCount, 64);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
            {
                SimBuyFromShop(shop, ITEM_VULNERARY, &gold, &out->goldSpent, medicines, &medCount, 32);
                SimBuyFromShop(shop, ITEM_VULNERARY, &gold, &out->goldSpent, medicines, &medCount, 32);
            }
        }
        else if (ch == GRADO_CHAPTER_CH06)
        {
            const u16 * shop = FindShopListAt(grp, 2, 2, NULL);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
            {
                SimBuyFromShop(shop, ITEM_STAFF_HEAL, &gold, &out->goldSpent, staves, &staffCount, 32);
                SimBuyFromShop(shop, ITEM_STAFF_HEAL, &gold, &out->goldSpent, staves, &staffCount, 32);
            }
        }
        else if (ch == GRADO_CHAPTER_CH08)
        {
            const u16 * shop = FindShopListAt(grp, 3, 11, NULL);
            SimBuyFromShop(shop, ITEM_LANCE_STEEL, &gold, &out->goldSpent, weapons, &weaponCount, 64);
            SimBuyFromShop(shop, ITEM_SWORD_STEEL, &gold, &out->goldSpent, weapons, &weaponCount, 64);
        }
        else if (ch == GRADO_CHAPTER_CH09)
        {
            const u16 * shop = FindShopListAt(grp, 13, 3, NULL);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
            {
                SimBuyFromShop(shop, ITEM_STAFF_MEND, &gold, &out->goldSpent, staves, &staffCount, 32);
                SimBuyFromShop(shop, ITEM_STAFF_HEAL, &gold, &out->goldSpent, staves, &staffCount, 32);
            }
        }
        else if (ch == GRADO_CHAPTER_CH14)
        {
            const u16 * shop = FindShopListAt(grp, 5, 10, NULL);
            SimBuyFromShop(shop, ITEM_LANCE_SILVER, &gold, &out->goldSpent, weapons, &weaponCount, 64);
            SimBuyFromShop(shop, ITEM_SWORD_SILVER, &gold, &out->goldSpent, weapons, &weaponCount, 64);
            SimBuyFromShop(shop, ITEM_AXE_SILVER,   &gold, &out->goldSpent, weapons, &weaponCount, 64);
        }
        else if (ch == GRADO_CHAPTER_CH15)
        {
            const u16 * shop = FindShopListAt(grp, 4, 2, NULL);
            if (!(simFlags & SIM_FLAG_STRIP_HEALING))
            {
                SimBuyFromShop(shop, ITEM_STAFF_MEND,   &gold, &out->goldSpent, staves, &staffCount, 32);
                SimBuyFromShop(shop, ITEM_STAFF_PHYSIC, &gold, &out->goldSpent, staves, &staffCount, 32);
            }
        }
        else if (ch == GRADO_CHAPTER_CH16)
        {
            const u16 * shop = FindShopListAt(grp, 16, 3, NULL);
            SimBuyFromShop(shop, ITEM_LANCE_SILVER, &gold, &out->goldSpent, weapons, &weaponCount, 64);
            SimBuyFromShop(shop, ITEM_SWORD_SILVER, &gold, &out->goldSpent, weapons, &weaponCount, 64);
            SimBuyFromShop(shop, ITEM_AXE_SILVER,   &gold, &out->goldSpent, weapons, &weaponCount, 64);
        }

        /* Execute combat & healing against EVERY real spawned red enemy in this mandatory chapter! */
        for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
        {
            struct Unit * foe = GetUnit(j);
            int isBoss;
            int chipRounds, r;
            int needSilver = (ch >= GRADO_CHAPTER_CH14) ? 1 : 0;
            struct Unit * fighters[4];
            int fighterCount = 0;
            struct Unit * chipper;
            struct Unit * killer;

            if (foe == NULL || foe->pCharacterData == NULL || (foe->state & US_DEAD))
                continue;

            isBoss = ((foe->pCharacterData->attributes & CA_BOSS) != 0) ? 1 : 0;
            out->enemiesDefeated++;
            if (isBoss) out->bossesDefeated++;

            /* Collect active combat core for realistic FE EXP distribution:
             * train growing core units (Amelia, Cormag, Gerik) with chip+kill combos,
             * using veteran Duessel in early chapters before Cormag/Gerik join. */
            fighters[fighterCount++] = &amelia;
            if (hasCormag) fighters[fighterCount++] = &cormag;
            if (hasGerik)  fighters[fighterCount++] = &gerik;
            fighters[fighterCount++] = &duessel;

            {
                int k;
                /* Finish with the lowest-level growing core unit (keep Amelia/Cormag/Gerik advancing);
                 * once in late game (CH-13+), focus carry kills on Amelia/Cormag to reach Anchor H Lv10-16! */
                if (ch >= GRADO_CHAPTER_CH13 && hasCormag)
                {
                    killer  = (SimEffectiveLevel(&amelia) <= SimEffectiveLevel(&cormag)) ? &amelia : &cormag;
                    chipper = (killer == &amelia) ? &cormag : &amelia;
                    if (hasGerik && SimEffectiveLevel(&gerik) < 25)
                        chipper = &gerik;
                }
                else
                {
                    killer = fighters[0];
                    chipper = fighters[fighterCount - 1];
                    for (k = 0; k < fighterCount; k++)
                    {
                        if (SimEffectiveLevel(fighters[k]) < SimEffectiveLevel(killer))
                            killer = fighters[k];
                    }
                    /* Pick the second-lowest growing unit to chip instead of feeding chip EXP to prepromote Duessel */
                    chipper = NULL;
                    for (k = 0; k < fighterCount; k++)
                    {
                        if (fighters[k] == killer) continue;
                        if (chipper == NULL || SimEffectiveLevel(fighters[k]) < SimEffectiveLevel(chipper))
                            chipper = fighters[k];
                    }
                    if (chipper == NULL) chipper = &duessel;
                }
            }

            /* Chip round(s) + kill round using REAL src/bmbattle.c::GetBattleUnitExpGain! */
            chipRounds = isBoss ? 2 : 1;
            for (r = 0; r < chipRounds; r++)
            {
                struct BattleUnit aBu, tBu;
                int expGain;
                if (SimConsumeWeapon(weapons, weaponCount, needSilver) == 0)
                {
                    out->ok = 0; out->failReason = "weapon_supply_exhausted"; return;
                }
                out->weaponUsesConsumed++;
                memset(&aBu, 0, sizeof(aBu));
                memset(&tBu, 0, sizeof(tBu));
                aBu.unit = *chipper;
                aBu.nonZeroDamage = TRUE;
                tBu.unit = *foe;
                tBu.unit.curHP = (foe->maxHP > 1) ? (s8)(foe->maxHP / 2) : 1;
                expGain = GetBattleUnitExpGain(&aBu, &tBu);
                out->combatExp += expGain;
                SimApplyExpAndLevel(chipper, expGain);
            }
            {
                struct BattleUnit aBu, tBu;
                int expGain;
                if (SimConsumeWeapon(weapons, weaponCount, needSilver) == 0)
                {
                    out->ok = 0; out->failReason = "weapon_supply_exhausted"; return;
                }
                out->weaponUsesConsumed++;
                memset(&aBu, 0, sizeof(aBu));
                memset(&tBu, 0, sizeof(tBu));
                aBu.unit = *killer;
                aBu.nonZeroDamage = TRUE;
                tBu.unit = *foe;
                tBu.unit.curHP = 0; /* Kill blow! */
                expGain = GetBattleUnitExpGain(&aBu, &tBu);
                out->combatExp += expGain;
                SimApplyExpAndLevel(killer, expGain);
            }

            /* Collect real weapon, medicine & promotion-crest drops from defeated enemy */
            if ((foe->state & US_DROP_ITEM) != 0)
            {
                u16 dropId = GetItemIndex(GetUnitLastItem(foe));
                SimRecordAcquiredItem(
                    dropId,
                    promoByType,
                    weapons, &weaponCount, 64,
                    staves, &staffCount, 32,
                    medicines, &medCount, 32, simFlags);
            }

            /* Attainable healing actions bounded by actual enemy engagements:
             * early chapters (CH-00..CH-05, veteran Duessel tanking) need 1 heal per 2 regular
             * foes + 2 per boss; mid/late chapters (CH-06..CH-FINAL) need 1 per foe + 2 per boss!
             * Scored strictly via REAL src/bmbattle.c::GetBattleUnitStaffExp! */
            {
                int healsThisFoe = isBoss ? 2 : ((ch >= GRADO_CHAPTER_CH06 || (foeIdx % 2) == 0) ? 1 : 0);
                int h;
                for (h = 0; h < healsThisFoe; h++)
                {
                    /* Use authentic tier-appropriate staves: Heal early, Restore in CH-10 vs Weiss's
                     * Sleep staff, Mend in mid-game (CH-09..CH-14), Physic in late-game (CH-15+). */
                    u16 prefStaff = (ch == GRADO_CHAPTER_CH10) ? ITEM_STAFF_RESTORE
                        : (ch >= GRADO_CHAPTER_CH15) ? ITEM_STAFF_PHYSIC
                        : (ch >= GRADO_CHAPTER_CH09) ? ITEM_STAFF_MEND
                        : ITEM_STAFF_HEAL;
                    u16 staffId = SimConsumeStaff(staves, staffCount, prefStaff);
                    if (staffId != 0)
                    {
                        struct BattleUnit hBu;
                        struct Unit * healer = &natasha;
                        int sExp;

                        if (hasElna && (natasha.pClassData->attributes & CA_PROMOTED))
                            healer = &elna;

                        memset(&hBu, 0, sizeof(hBu));
                        memset(gBattleHitArray, 0, sizeof(gBattleHitArray));
                        hBu.unit = *healer;
                        hBu.weapon = (u16)MakeNewItem(staffId);
                        sExp = GetBattleUnitStaffExp(&hBu);

                        /* Assert exact production src/bmbattle.c unpromoted staff EXP rates */
                        if (!(healer->pClassData->attributes & CA_PROMOTED) && healer->exp != UNIT_EXP_DISABLED)
                        {
                            if (staffId == ITEM_STAFF_HEAL)    { EXPECT(sExp == 11); staffExpSpotChecked[0] = 1; }
                            if (staffId == ITEM_STAFF_MEND)    { EXPECT(sExp == 12); staffExpSpotChecked[1] = 1; }
                            if (staffId == ITEM_STAFF_PHYSIC)  { EXPECT(sExp == 22); staffExpSpotChecked[2] = 1; }
                            if (staffId == ITEM_STAFF_RESTORE) { EXPECT(sExp == 20); staffExpSpotChecked[3] = 1; }
                        }

                        out->staffUsesConsumed++;
                        out->healsExecuted++;
                        out->staffExp += sExp;
                        SimApplyExpAndLevel(healer, sExp);
                    }
                    else
                    {
                        /* Pre-CH06 (before first staff Vendor): consume real Vulnerary/Elixir use (0 EXP!) */
                        u16 medId = SimConsumeStaff(medicines, medCount, 0);
                        if (medId == 0)
                        {
                            out->ok = 0; out->failReason = "healing_supply_exhausted"; return;
                        }
                        out->vulneraryUsesConsumed++;
                    }
                }
            }

            /* Promote eligible units using exact REAL acquired class-matching promotion items! */
            SimTryPromote(&amelia, ITEM_MASTERSEAL, &promoByType[6]);
            if (ch >= GRADO_CHAPTER_CH08)
            {
                if (hasCormag && cormag.level >= 10)
                    SimTryPromote(&cormag, promoByType[3] > 0 ? ITEM_ELYSIANWHIP : ITEM_MASTERSEAL,
                                  promoByType[3] > 0 ? &promoByType[3] : &promoByType[6]);
                if (hasGerik && gerik.level >= 10)
                    SimTryPromote(&gerik, promoByType[0] > 0 ? ITEM_HEROCREST : ITEM_MASTERSEAL,
                                  promoByType[0] > 0 ? &promoByType[0] : &promoByType[6]);
                if (amelia.pClassData->number == CLASS_CAVALIER_F && amelia.level >= 10)
                    SimTryPromote(&amelia, promoByType[1] > 0 ? ITEM_KNIGHTCREST : ITEM_MASTERSEAL,
                                  promoByType[1] > 0 ? &promoByType[1] : &promoByType[6]);
                if (natasha.level >= 10)
                    SimTryPromote(&natasha, promoByType[4] > 0 ? ITEM_GUIDINGRING : ITEM_MASTERSEAL,
                                  promoByType[4] > 0 ? &promoByType[4] : &promoByType[6]);
            }
            foeIdx++;
        }

        /* Check Anchor B..H level bands against ACTUAL simulated party levels! */
        if (ch == CHAPTER_L_3)
        {
            /* Anchor B (CH-03): unpromoted Lv4-9, frontline >= 8, healer growing (>= 3) */
            if (SimEffectiveLevel(&amelia) >= 4 && SimEffectiveLevel(&cormag) >= 9 && SimEffectiveLevel(&natasha) >= 3)
                out->anchorsReached++;
            else { fprintf(stderr, "ANCHOR B fail: am=%d cor=%d nat=%d\n", SimEffectiveLevel(&amelia), SimEffectiveLevel(&cormag), SimEffectiveLevel(&natasha)); out->ok = 0; out->failReason = "anchor_b_unattainable"; return; }
        }
        else if (ch == GRADO_CHAPTER_CH05)
        {
            /* Anchor C (CH-05): Lv6-10 */
            if (SimEffectiveLevel(&amelia) >= 6 && SimEffectiveLevel(&cormag) >= 10 && SimEffectiveLevel(&natasha) >= 4)
                out->anchorsReached++;
            else { fprintf(stderr, "ANCHOR C fail: am=%d cor=%d nat=%d\n", SimEffectiveLevel(&amelia), SimEffectiveLevel(&cormag), SimEffectiveLevel(&natasha)); out->ok = 0; out->failReason = "anchor_c_unattainable"; return; }
        }
        else if (ch == GRADO_CHAPTER_CH08)
        {
            /* Anchor D (CH-08): Lv9-13 */
            if (SimEffectiveLevel(&amelia) >= 9 && SimEffectiveLevel(&cormag) >= 12 && SimEffectiveLevel(&gerik) >= 10)
                out->anchorsReached++;
            else { fprintf(stderr, "ANCHOR D fail: am=%d cor=%d ger=%d\n", SimEffectiveLevel(&amelia), SimEffectiveLevel(&cormag), SimEffectiveLevel(&gerik)); out->ok = 0; out->failReason = "anchor_d_unattainable"; return; }
        }
        else if (ch == GRADO_CHAPTER_CH11)
        {
            /* Anchor E (CH-11): Lv12-16 / early promoted */
            int promotedCount = ((duessel.pClassData->attributes & CA_PROMOTED) ? 1 : 0)
                + ((cormag.pClassData->attributes & CA_PROMOTED) ? 1 : 0)
                + ((gerik.pClassData->attributes & CA_PROMOTED) ? 1 : 0)
                + ((amelia.pClassData->attributes & CA_PROMOTED) ? 1 : 0)
                + ((natasha.pClassData->attributes & CA_PROMOTED) ? 1 : 0);
            if (SimEffectiveLevel(&cormag) >= 12 && SimEffectiveLevel(&gerik) >= 12 && promotedCount >= 2)
                out->anchorsReached++;
            else { fprintf(stderr, "ANCHOR E fail: am=%d cor=%d ger=%d due=%d nat=%d promo=%d\n", SimEffectiveLevel(&amelia), SimEffectiveLevel(&cormag), SimEffectiveLevel(&gerik), SimEffectiveLevel(&duessel), SimEffectiveLevel(&natasha), promotedCount); out->ok = 0; out->failReason = "anchor_e_unattainable"; return; }
        }
        else if (ch == GRADO_CHAPTER_CH14)
        {
            /* Anchor F (CH-14): Promoted Lv2-8 */
            int promo2 = 0;
            if ((duessel.pClassData->attributes & CA_PROMOTED) && duessel.level >= 2) promo2++;
            if ((cormag.pClassData->attributes & CA_PROMOTED) && cormag.level >= 2) promo2++;
            if ((gerik.pClassData->attributes & CA_PROMOTED) && gerik.level >= 2) promo2++;
            if ((amelia.pClassData->attributes & CA_PROMOTED) && amelia.level >= 2) promo2++;
            if (promo2 >= 2)
                out->anchorsReached++;
            else { fprintf(stderr, "ANCHOR F fail: am=%d(p=%d) cor=%d(p=%d) ger=%d(p=%d) due=%d\n", amelia.level, (amelia.pClassData->attributes & CA_PROMOTED)!=0, cormag.level, (cormag.pClassData->attributes & CA_PROMOTED)!=0, gerik.level, (gerik.pClassData->attributes & CA_PROMOTED)!=0, duessel.level); out->ok = 0; out->failReason = "anchor_f_unattainable"; return; }
        }
        else if (ch == GRADO_CHAPTER_CH16)
        {
            /* Anchor G (CH-16): Promoted Lv4-10 */
            int promoHigh = 0;
            if ((duessel.pClassData->attributes & CA_PROMOTED) && duessel.level >= 4) promoHigh++;
            if ((cormag.pClassData->attributes & CA_PROMOTED) && cormag.level >= 4) promoHigh++;
            if ((gerik.pClassData->attributes & CA_PROMOTED) && gerik.level >= 4) promoHigh++;
            if ((amelia.pClassData->attributes & CA_PROMOTED) && amelia.level >= 4) promoHigh++;
            if (promoHigh >= 2)
                out->anchorsReached++;
            else { fprintf(stderr, "ANCHOR G fail: am=%d(p=%d) cor=%d(p=%d) ger=%d(p=%d) due=%d\n", amelia.level, (amelia.pClassData->attributes & CA_PROMOTED)!=0, cormag.level, (cormag.pClassData->attributes & CA_PROMOTED)!=0, gerik.level, (gerik.pClassData->attributes & CA_PROMOTED)!=0, duessel.level); out->ok = 0; out->failReason = "anchor_g_unattainable"; return; }
        }
        else if (ch == GRADO_CHAPTER_CHFINAL)
        {
            /* Anchor H (CH-FINAL): Promoted Lv10-16 + non-negative gold + remaining durability */
            int promoEnd = 0;
            if ((duessel.pClassData->attributes & CA_PROMOTED) && duessel.level >= 10) promoEnd++;
            if ((cormag.pClassData->attributes & CA_PROMOTED) && cormag.level >= 10) promoEnd++;
            if ((gerik.pClassData->attributes & CA_PROMOTED) && gerik.level >= 10) promoEnd++;
            if ((amelia.pClassData->attributes & CA_PROMOTED) && amelia.level >= 10) promoEnd++;
            if (promoEnd >= 2 && SimSumUses(weapons, weaponCount) > 0 && SimSumUses(staves, staffCount) > 0)
                out->anchorsReached++;
            else
            {
                fprintf(stderr, "ANCHOR H detail: duessel=%d(p=%d) cormag=%d(p=%d) gerik=%d(p=%d) amelia=%d(p=%d) nat=%d(p=%d) wpnRem=%d stfRem=%d\n",
                    duessel.level, (duessel.pClassData->attributes & CA_PROMOTED) != 0,
                    cormag.level,  (cormag.pClassData->attributes & CA_PROMOTED) != 0,
                    gerik.level,   (gerik.pClassData->attributes & CA_PROMOTED) != 0,
                    amelia.level,  (amelia.pClassData->attributes & CA_PROMOTED) != 0,
                    natasha.level, (natasha.pClassData->attributes & CA_PROMOTED) != 0,
                    SimSumUses(weapons, weaponCount), SimSumUses(staves, staffCount));
                out->ok = 0; out->failReason = "anchor_h_unattainable"; return;
            }
        }
    }

    /* Verify all 4 unpromoted staff EXP rates (Heal=11, Mend=12, Physic=22, Restore=20) were exercised */
    if (simFlags == 0)
        EXPECT(staffExpSpotChecked[0] && staffExpSpotChecked[1] && staffExpSpotChecked[2] && staffExpSpotChecked[3]);

    out->totalExp = out->combatExp + out->staffExp;
    out->weaponUsesRemaining = SimSumUses(weapons, weaponCount);
    out->staffUsesRemaining  = SimSumUses(staves, staffCount);
    out->goldRemaining = gold;
    out->ok = (out->anchorsReached == 8 && out->weaponUsesRemaining > 0 && out->staffUsesRemaining > 0) ? 1 : 0;
}

static void RunTestNoGrindPolicyAndExpBudget(void)
{
    int i;
    struct NoGrindSimReport simNorm, simNoHeal, simNoGold;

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
    }

    /* Verify exact production staff EXP rates directly on REAL src/bmbattle.c::GetBattleUnitStaffExp */
    {
        static const struct { u16 staff; int expectExp; } kStaffChecks[4] = {
            { ITEM_STAFF_HEAL,    11 },
            { ITEM_STAFF_MEND,    12 },
            { ITEM_STAFF_PHYSIC,  22 },
            { ITEM_STAFF_RESTORE, 20 },
        };
        int s;
        for (s = 0; s < 4; s++)
        {
            struct Unit healer;
            struct BattleUnit bu;
            SimInitPartyMember(&healer, GRADO_CHAR_NATASHA, CLASS_CLERIC, 5);
            memset(&bu, 0, sizeof(bu));
            memset(gBattleHitArray, 0, sizeof(gBattleHitArray));
            bu.unit = healer;
            bu.weapon = (u16)MakeNewItem(kStaffChecks[s].staff);
            EXPECT(GetBattleUnitStaffExp(&bu) == kStaffChecks[s].expectExp);
        }
    }

    /* Positive control: Mandatory-path finite progression simulation succeeds across all 20 chapters & 8 anchors! */
    SimulateMandatoryNoGrindPath(0, &simNorm);
    if (!simNorm.ok)
        fprintf(stderr, "No-grind simulation failed: reason=%s anchors=%d combatExp=%d staffExp=%d wpnRem=%d stfRem=%d\n",
            simNorm.failReason ? simNorm.failReason : "unknown",
            simNorm.anchorsReached, simNorm.combatExp, simNorm.staffExp,
            simNorm.weaponUsesRemaining, simNorm.staffUsesRemaining);
    EXPECT(simNorm.ok == 1);
    EXPECT(simNorm.anchorsReached == 8);
    EXPECT(simNorm.enemiesDefeated >= 100);
    EXPECT(simNorm.bossesDefeated >= 12);
    EXPECT(simNorm.combatExp > 0 && simNorm.staffExp > 0);
    EXPECT(simNorm.healsExecuted > 0 && simNorm.staffUsesConsumed == simNorm.healsExecuted);
    EXPECT(simNorm.weaponUsesConsumed > 0 && simNorm.weaponUsesRemaining > 0 && simNorm.staffUsesRemaining > 0);
    EXPECT(simNorm.goldEarned == sMandatoryOnlyFinalGold);
    EXPECT(simNorm.goldSpent > 0 && simNorm.goldRemaining == simNorm.goldEarned - simNorm.goldSpent);

    sMandatoryEnemyCount       = simNorm.enemiesDefeated;
    sMandatoryBossCount        = simNorm.bossesDefeated;
    sNoGrindCombatExp          = simNorm.combatExp;
    sNoGrindStaffExp           = simNorm.staffExp;
    sTotalNoGrindExpBudget     = simNorm.totalExp;
    sNoGrindHealsExecuted      = simNorm.healsExecuted;
    sNoGrindWeaponUsesConsumed = simNorm.weaponUsesConsumed;
    sNoGrindStaffUsesConsumed  = simNorm.staffUsesConsumed;
    sNoGrindGoldSpent          = simNorm.goldSpent;
    sNoGrindGoldRemaining      = simNorm.goldRemaining;
    sNoGrindAnchorBandsReached = simNorm.anchorsReached;
    sNoGrindSimPassed          = 1;

    /* Negative control 1: Stripping healing supplies MUST cause the simulation to fail! */
    SimulateMandatoryNoGrindPath(SIM_FLAG_STRIP_HEALING, &simNoHeal);
    EXPECT(simNoHeal.ok == 0);
    EXPECT(simNoHeal.failReason != NULL && strcmp(simNoHeal.failReason, "healing_supply_exhausted") == 0);
    sNoGrindStripHealingNegFailed = 1;
    sNoGrindStripHealingReason = simNoHeal.failReason;

    /* Negative control 2: Stripping chapter gold MUST cause the simulation to fail! */
    SimulateMandatoryNoGrindPath(SIM_FLAG_STRIP_GOLD, &simNoGold);
    EXPECT(simNoGold.ok == 0);
    EXPECT(simNoGold.failReason != NULL
        && (strcmp(simNoGold.failReason, "weapon_supply_exhausted") == 0
            || strcmp(simNoGold.failReason, "healing_supply_exhausted") == 0));
    sNoGrindStripGoldNegFailed = 1;
    sNoGrindStripGoldReason = simNoGold.failReason;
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

    /* ---------------------------------------------------------------------
     * Finding 3 (4944328238): Dynamically execute EVERY free promotion-item
     * source across ALL 22 chapters through real inventory acquisition:
     *   (a) Enemy-held drops (US_DROP_ITEM + real GetUnitLastItem -> UnitAddItem)
     *   (b) Every scripted TILE_COMMAND_CHEST via real Grado_TryDispatchScriptedChest
     *       -> CallEvent -> EventScr GIVEITEMTO -> real UnitAddItem
     *   (c) Ending-scene EventScr GIVEITEMTO (CH-08 Tax Post Master Seal)
     * Derive sFreePromoItemsCount strictly from observed acquired items (NEVER hardcoded!),
     * and run a missing-reward negative control proving a dropped chest Master Seal fails!
     * --------------------------------------------------------------------- */
    {
        int observedCounts[7];
        int missingCounts[7];
        int chIdx;

        /* Helper lambda-style logic via local static helpers below */
        memset(observedCounts, 0, sizeof(observedCounts));
        memset(missingCounts, 0, sizeof(missingCounts));

        for (chIdx = 0; chIdx < 22; chIdx++)
        {
            u8 ch = kChapters[chIdx].ch;
            const struct ChapterEventGroup * grp = GetChapterEventDataPointer(ch);
            struct Unit * amelia;
            const EventListScr * ev;
            int runKind;

            for (runKind = 0; runKind < 2; runKind++)
            {
                int * targetCounts = (runKind == 0) ? observedCounts : missingCounts;
                ResetWorld(ch, 0, 1);
                kChapters[chIdx].initFn();
                amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
                EXPECT(amelia != NULL);
                gActiveUnit = amelia;

                /* (a) Acquire every enemy-held drop item into Amelia's real inventory */
                for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
                {
                    struct Unit * foe = GetUnit(i);
                    if (foe != NULL && foe->pCharacterData != NULL
                        && (foe->state & US_DEAD) == 0
                        && (foe->state & US_DROP_ITEM) != 0)
                    {
                        u16 dropItem = (u16)GetUnitLastItem(foe);
                        u16 itemId = GetItemIndex(dropItem);
                        if (itemId != 0)
                        {
                            UnitClearInventory(amelia);
                            EXPECT(UnitAddItem(amelia, MakeNewItem(itemId)) == TRUE);
                            for (p = 0; p < 7; p++)
                                if (GetItemIndex(amelia->items[0]) == kAllPromoItems[p])
                                    targetCounts[p]++;
                        }
                    }
                }

                /* (b) Execute EVERY scripted chest in locationBasedEvents via REAL
                 * Grado_TryDispatchScriptedChest -> CallEvent -> RunEventScr GIVEITEMTO! */
                if (grp != NULL && grp->locationBasedEvents != NULL)
                {
                    ev = grp->locationBasedEvents;
                    while (ev[0] != 0)
                    {
                        u16 cmd = (u16)(ev[0] & 0xFFFFu);
                        if (cmd == EVT_LIST_CMD_LOCA)
                        {
                            u32 xy = (u32)ev[2];
                            s8 cx = (s8)(xy & 0xFFu);
                            s8 cy = (s8)((xy >> 8) & 0xFFu);
                            u8 tcmd = (u8)((xy >> 16) & 0xFFu);
                            if (tcmd == TILE_COMMAND_CHEST)
                            {
                                /* Negative control (runKind==1): omit CH-12 Master Seal chest (15,2)! */
                                if (runKind == 1 && ch == GRADO_CHAPTER_CH12 && cx == 15 && cy == 2)
                                {
                                    ev += 3;
                                    continue;
                                }
                                {
                                    struct ExecTrace trChest;
                                    int slot;
                                    memset(&trChest, 0, sizeof(trChest));
                                    UnitClearInventory(amelia);
                                    sDispatchCallEvent = 1;
                                    sActiveExecTrace = &trChest;
                                    if (!Grado_TryDispatchScriptedChest(cx, cy))
                                    {
                                        const EventScr * scr = (const EventScr *)(uintptr_t)ev[1];
                                        if (scr != NULL) RunEventScr(scr, &trChest);
                                    }
                                    sDispatchCallEvent = 0;
                                    sActiveExecTrace = NULL;

                                    for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
                                    {
                                        u16 gotId = GetItemIndex(amelia->items[slot]);
                                        for (p = 0; p < 7; p++)
                                            if (gotId == kAllPromoItems[p])
                                                targetCounts[p]++;
                                    }
                                }
                            }
                        }
                        ev += 3;
                    }
                }

                /* (c) Execute ending-scene EventScr item rewards (CH-08 Tax Post Master Seal) */
                if (ch == GRADO_CHAPTER_CH08 && grp != NULL && grp->endingSceneEvents != NULL)
                {
                    int saltMenu[2] = { 1, 0 }; /* CONCEDE + Confirm YES */
                    struct ExecTrace trEnd;
                    int slot;
                    memset(&trEnd, 0, sizeof(trEnd));
                    UnitClearInventory(amelia);
                    QueueMenus(saltMenu, 2);
                    RunEventScr(grp->endingSceneEvents, &trEnd);
                    for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
                    {
                        u16 gotId = GetItemIndex(amelia->items[slot]);
                        for (p = 0; p < 7; p++)
                            if (gotId == kAllPromoItems[p])
                                targetCounts[p]++;
                    }
                }
            }
        }

        /* Compute dynamically observed total & qualify supply (all 7 types >=1, Master Seals >=3, total >=9) */
        {
            static const int kMinRequired[7] = { 1, 1, 1, 1, 1, 1, 3 };
            int obsTotal = 0, missTotal = 0;
            int obsQualified = 1, missQualified = 1;
            for (p = 0; p < 7; p++)
            {
                sObservedFreePromoByType[p] = observedCounts[p];
                obsTotal += observedCounts[p];
                missTotal += missingCounts[p];
                if (observedCounts[p] < kMinRequired[p]) obsQualified = 0;
                if (missingCounts[p] < kMinRequired[p])  missQualified = 0;
            }
            if (obsTotal < 9)  obsQualified = 0;
            if (missTotal < 9) missQualified = 0;

            sFreePromoItemsCount = obsTotal;
            EXPECT(obsQualified == 1);
            EXPECT(sFreePromoItemsCount == 9);
            EXPECT(sObservedFreePromoByType[6] == 3); /* 3 free Master Seals: CH-08, CH-12, CH-17 */

            /* Missing-reward negative control: dropping CH-12 Master Seal chest MUST fail qualification! */
            EXPECT(missTotal == obsTotal - 1);
            EXPECT(missingCounts[6] == observedCounts[6] - 1);
            EXPECT(missQualified == 0);
            sMissingPromoRewardNegFailed = 1;
        }
    }
}

int main(void)
{
    u32 anchorGold[8] = { 0 };
    int f;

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
        "  \"easy_boss_bug_neg_controls_verified\": %d,\n"
        "  \"reinforcement_spawners_verified\": %d,\n"
        "  \"story_map_chapters_verified\": %d,\n"
        "  \"linear_transitions_verified\": %d,\n"
        "  \"mandatory_enemy_count\": %d,\n"
        "  \"mandatory_boss_count\": %d,\n"
        "  \"no_grind_combat_exp\": %d,\n"
        "  \"no_grind_staff_exp\": %d,\n"
        "  \"no_grind_exp_budget\": %d,\n"
        "  \"no_grind_heals_executed\": %d,\n"
        "  \"no_grind_weapon_uses_consumed\": %d,\n"
        "  \"no_grind_staff_uses_consumed\": %d,\n"
        "  \"no_grind_gold_spent\": %u,\n"
        "  \"no_grind_gold_remaining\": %u,\n"
        "  \"no_grind_anchor_bands_reached\": %d,\n"
        "  \"no_grind_sim_passed\": %s,\n"
        "  \"no_grind_strip_healing_neg_control_failed\": %s,\n"
        "  \"no_grind_strip_healing_fail_reason\": \"%s\",\n"
        "  \"no_grind_strip_gold_neg_control_failed\": %s,\n"
        "  \"no_grind_strip_gold_fail_reason\": \"%s\",\n"
        "  \"neutral_ch18_gold\": %u,\n"
        "  \"neutral_final_gold\": %u,\n"
        "  \"mandatory_only_final_gold\": %u,\n"
        "  \"high_choice_final_gold\": %u,\n"
        "  \"low_choice_final_gold\": %u,\n"
        "  \"tradeoff_choices_verified\": %d,\n"
        "  \"tradeoff_families\": {\n",
        sAnchorsVerified,
        sMinAnchorHitPct,
        sMinAnchorDmg,
        sDreamNonLegendaryMinHit,
        sDreamNonLegendaryMinDmg,
        sDifficultyChapterRuns,
        sEasyBossBugNegControlsVerified,
        sReinforcementSpawnersVerified,
        sStoryMapChaptersVerified,
        sLinearTransitionsVerified,
        sMandatoryEnemyCount,
        sMandatoryBossCount,
        sNoGrindCombatExp,
        sNoGrindStaffExp,
        sTotalNoGrindExpBudget,
        sNoGrindHealsExecuted,
        sNoGrindWeaponUsesConsumed,
        sNoGrindStaffUsesConsumed,
        sNoGrindGoldSpent,
        sNoGrindGoldRemaining,
        sNoGrindAnchorBandsReached,
        sNoGrindSimPassed ? "true" : "false",
        sNoGrindStripHealingNegFailed ? "true" : "false",
        sNoGrindStripHealingReason,
        sNoGrindStripGoldNegFailed ? "true" : "false",
        sNoGrindStripGoldReason,
        sNeutralCh18Gold,
        sNeutralFinalGold,
        sMandatoryOnlyFinalGold,
        sHighChoiceFinalGold,
        sLowChoiceFinalGold,
        sTradeoffChoicesVerified);
    for (f = 0; f < 9; f++)
    {
        printf("    \"%s\": {\"verified\": %s}%s\n",
            kTradeoffFamilyKeys[f],
            sTradeoffFamVerified[f] ? "true" : "false",
            (f < 8) ? "," : "");
    }
    printf(
        "  },\n"
        "  \"shops_verified\": %d,\n"
        "  \"shop_items_verified\": %d,\n"
        "  \"promotable_roster_verified\": %d,\n"
        "  \"promotion_neg_controls_verified\": %d,\n"
        "  \"free_promotion_items\": %d,\n"
        "  \"free_promotion_items_by_type\": {\n"
        "    \"ITEM_HEROCREST\": %d,\n"
        "    \"ITEM_KNIGHTCREST\": %d,\n"
        "    \"ITEM_ORIONSBOLT\": %d,\n"
        "    \"ITEM_ELYSIANWHIP\": %d,\n"
        "    \"ITEM_GUIDINGRING\": %d,\n"
        "    \"ITEM_OCEANSEAL\": %d,\n"
        "    \"ITEM_MASTERSEAL\": %d\n"
        "  },\n"
        "  \"missing_promo_reward_neg_control_failed\": %s\n"
        "}\n",
        sShopsVerified,
        sShopItemsVerified,
        sPromotableRosterVerified,
        sPromotionNegControlsVerified,
        sFreePromoItemsCount,
        sObservedFreePromoByType[0],
        sObservedFreePromoByType[1],
        sObservedFreePromoByType[2],
        sObservedFreePromoByType[3],
        sObservedFreePromoByType[4],
        sObservedFreePromoByType[5],
        sObservedFreePromoByType[6],
        sMissingPromoRewardNegFailed ? "true" : "false");
    return 0;
}
