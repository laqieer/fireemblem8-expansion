#include "global.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bm.h"
#include "bmarena.h"
#include "bmbattle.h"
#include "bmdifficulty.h"
#include "bmitem.h"
#include "bmitemuse.h"
#include "bmmenu.h"
#include "bmmind.h"
#include "bmphase.h"
#include "bmreliance.h"
#include "bmsave.h"
#include "bmshop.h"
#include "bmtrap.h"
#include "bmunit.h"
#include "uiselecttarget.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "event.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "expansion_autoplay_internal.h"
#include "expansion_custom_terrain.h"
#include "fontgrp.h"
#include "hardware.h"
#include "proc.h"
#include "rng.h"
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
/* Real decoded .mar / .tmx map terrain tables for all 22 chapters. */
#include "grado_m9_map_terrain.h"

/* Production symbols from real FE8 (src/bmunit.c, src/bmbattle.c, src/bmitem.c,
 * src/bmitemuse.c, src/classchg-data.c) & Grado providers */
extern CONST_DATA u8 gPromoJidLut[][2];
extern CONST_DATA struct ItemData gItemData[];
extern CONST_DATA struct ClassData gClassData[];
extern s8 CanUnitUsePromotionItem(struct Unit * unit, int item);
extern u8 ArmoryCommandUsability(const struct MenuItemDef * def, int number);
extern u8 VendorCommandUsability(const struct MenuItemDef * def, int number);
extern u32 GetBattleMapKind(void);
extern bool __real_Grado_TryDispatchScriptedChest(s8 x, s8 y);
extern void __real_UnitApplyBonusLevels(struct Unit * unit, int levelCount);
extern int __real_NextRN_100(void);
extern int __real_NextRN_N(int max);
extern s8 __real_Roll1RN(int threshold);
extern s8 __real_Roll2RN(int threshold);

/* Global engine RAM surfaces not owned by linked src/bmunit.c / src/bmbattle.c */
struct PlaySt gPlaySt;
struct ArenaData gArenaState;
struct Unit * gActiveUnit = NULL;
u32 gEventSlots[EVENT_SLOT_COUNT];
u8 gPermanentFlagBits[0x20];
u8 gChapterFlagBits[0x10];
struct ActionData gActionData;
struct BmSt gBmSt;
struct ExpansionAutoplayTelemetry gExpansionAutoplayTelemetry;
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

static u8 sTestBmMapUnitRows[34][34];
static u8 * sTestBmMapUnitPtrs[34];
u8 ** gBmMapUnit = &sTestBmMapUnitPtrs[1];
static u8 sTestBmMapTerrainRows[32][32];
static u8 * sTestBmMapTerrainPtrs[32];
u8 ** gBmMapTerrain = sTestBmMapTerrainPtrs;
struct Vec2 gBmMapSize = { 26, 20 };
static u16 sTestConvoyItems[200];
static struct Trap sTestTraps[64];
static int sBonusLevelCalls = 0;
static int sLastBonusLevelDelta = 0;
static int sTestGameClock = 12345;
static char sDummyStr[] = "M9";
static int sControlledRn100 = 50;
static int sUseControlledRn = 1;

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
    u16 mnc2Dest;
    int hitMnc4;
};

static int sDispatchCallEvent = 0;
static struct ExecTrace * sActiveExecTrace = NULL;
static int sCallEventCount = 0;
static const u16 * sLastCalledEvent = NULL;
static int sVanillaChestOpeningCalls = 0;
static int sRealScriptedChestDispatches = 0;
static int sSuppressChestDispatch = 0;
static u8 sSuppressChestDispatchCh = 0xFF;
static s8 sSuppressChestDispatchX = -1;
static s8 sSuppressChestDispatchY = -1;
static u8 sOverrideLocEventsChapter = 0xFF;
static const EventListScr * sOverrideLocEvents = NULL;
static int sTestSelectTargetCount = 0;

/* Metrics emitted as structured JSON */
static int sAnchorsVerified = 0;
static int sBossDreamTerrainId = 0;
static int sBossDreamTerrainAvoid = 0;
static int sBossDreamTerrainDef = 0;
static int sCh08KrahlFoughtBeforeClear = 0;
static int sCh08PostClearRewardsDeferred = 0;
static int sDifficultyChapterRuns = 0;
static int sEasyBossBugNegControlsVerified = 0;
static int sReinforcementSpawnersVerified = 0;
static int sStoryMapChaptersVerified = 0;
static int sLinearTransitionsVerified = 0;
static int sOptionalBranchesVerified = 0;
static int sMnc2NegControlsVerified = 0;
static int sMandatoryEnemyCount = 0;
static int sMandatoryBossCount = 0;
static int sTotalNoGrindExpBudget = 0;
static int sNoGrindCombatExp = 0;
static int sNoGrindStaffExp = 0;
static int sNoGrindHealsExecuted = 0;
static int sNoGrindHpLostTotal = 0;
static int sNoGrindHpLevelUpGapTotal = 0;
static int sNoGrindHpHealedTotal = 0;
static int sNoGrindWeaponUsesConsumed = 0;
static int sNoGrindStaffUsesConsumed = 0;
static u32 sNoGrindGoldSpent = 0;
static u32 sNoGrindGoldRemaining = 0;
static int sNoGrindAnchorBandsReached = 0;
static int sNoGrindDeployCapChaptersEnforced = 0;
static int sNoGrindCh09PreBattleDeployed = 0;
static int sNoGrindBenchExclusionNegVerified = 0;
static int sNoGrindMissesObserved = 0;
static int sNoGrindHpDrainHitsObserved = 0;
static int sNoGrindMissControlVerified = 0;
static int sNoGrindNosferatuDrainControlVerified = 0;
static int sResourceBudgetSimPassed = 0;
static int sLegalTurnClearabilityPassed = 0;
static int sLegalTurnChaptersCleared = 0;
static int sLegalTurnTotalTurns = 0;
static int sLegalTurnPlayerActions = 0;
static int sLegalTurnEnemyPhaseActions = 0;
static int sLegalTurnEnemyPhaseCombats = 0;
static int sLegalTurnTurnEventsFired = 0;
static int sLegalTurnCh16FissuresOpened = 0;
static int sLegalTurnHealsExecuted = 0;
static int sLegalTurnTerrainHealsApplied = 0;
static int sLegalTurnTerrainHpRestored = 0;
static int sLegalTurnEnemyStaffCasts = 0;
static int sLegalTurnEnemyStatusStaffHits = 0;
static int sLegalTurnRestoresExecuted = 0;
static int sLegalTurnStatusSkippedTurns = 0;
static int sLegalTurnChestsOpened = 0;
static int sLegalTurnHpDrainHitsObserved = 0;
static int sLegalTurnTeleportViolations = 0;
static int sLegalTurnDoubleActionViolations = 0;
static int sLegalTurnRangeViolations = 0;
static int sLegalTurnBlockedRouteRejected = 0;
static int sLegalTurnBlockedRouteControlsVerified = 0;
static int sLegalTurnSecondaryWeaponControlVerified = 0;
static int sLegalTurnExposedEscortRejected = 0;
static int sLegalTurnRegenNegControlVerified = 0;
static int sLegalTurnSleepControlVerified = 0;
static int sLegalTurnRestoreControlVerified = 0;
static int sLegalTurnBallistaControlVerified = 0;
static int sLegalTurnEnemyBallistaShots = 0;
static int sNoGrindSimPassed = 0;
static int sNoGrindStripHealingNegFailed = 0;
static int sNoGrindStripGoldNegFailed = 0;
static int sNoGrindUnkillableNegFailed = 0;
static int sNoGrindUnkillableCombatExp = -1;
static int sNoGrindStripWeaponsNegFailed = 0;
static int sNoGrindChestsOpened = 0;
static int sNoGrindLockpickUsesConsumed = 0;
static int sNoGrindChestKeyUsesConsumed = 0;
static u32 sNoGrindChestKeyGoldSpent = 0;
static int sNoGrindCh04SeparateRouteVerified = 0;
static int sChestMissingRegistrationNegControlsVerified = 0;
static int sNoGrindNoKeyOpenerNegControlsVerified = 0;
static int sNoGrindStripKeysNegFailed = 0;
static int sNoGrindStripKeysChestsOpened = -1;
static u32 sNoGrindStripKeysGoldLost = 0;
static const char * sNoGrindStripHealingReason = "";
static const char * sNoGrindStripGoldReason = "";
static const char * sNoGrindUnkillableReason = "";
static const char * sNoGrindStripWeaponsReason = "";
static const char * sNoGrindStripKeysReason = "";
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

/* RNG wrappers over REAL linked src/rng.c:
 * - When sUseControlledRn == 1 (autolevel monotonicity comparisons across Easy/Normal/Hard),
 *   exact half-up rounding eliminates single-chapter RNG jitter.
 * - When sUseControlledRn == 0 (mandatory no-grind simulation + Miss & Nosferatu HP-drain
 *   unit controls), ALL calls forward directly to REAL compiled src/rng.c with InitRN(seed),
 *   real 2RN Roll2RN / BattleRoll2RN, and real 1RN Roll1RN / BattleRoll1RN! */
int __wrap_NextRN_100(void)
{
    if (sUseControlledRn)
        return sControlledRn100;
    return __real_NextRN_100();
}
int __wrap_NextRN_N(int max)
{
    if (sUseControlledRn)
        return (max > 0) ? (max / 2) : 0;
    return __real_NextRN_N(max);
}
s8 __wrap_Roll1RN(int threshold)
{
    if (sUseControlledRn)
        return (threshold > sControlledRn100) ? TRUE : FALSE;
    return __real_Roll1RN(threshold);
}
s8 __wrap_Roll2RN(int threshold)
{
    if (sUseControlledRn)
        return (threshold > sControlledRn100) ? TRUE : FALSE;
    return __real_Roll2RN(threshold);
}
void DisableAllLightRunes(void) {}
void EnableAllLightRunes(void) {}
void ExpansionAutoplay_RecordRelationCheck(int leftSlot, int rightSlot, bool allied)
{
    (void)leftSlot;
    (void)rightSlot;
    (void)allied;
}
int GetTerrainHealAmount(int terrainId)
{
    return ExpansionTerrain_GetHealAmount(terrainId);
}
s8 GetTerrainHealsStatus(int terrainId)
{
    return ExpansionTerrain_GetHealsStatus(terrainId);
}
void PidStatsRecordBattleRes(void) {}
void PidStatsAddBattleAmt(struct Unit * unit) { (void)unit; }
static struct Trap * FindActiveBallistaTrapAt(int xPos, int yPos)
{
    int i;
    for (i = 0; i < 64; i++)
    {
        if (sTestTraps[i].type == TRAP_BALLISTA
            && sTestTraps[i].xPos == (u8)xPos
            && sTestTraps[i].yPos == (u8)yPos
            && sTestTraps[i].extra != 0
            && sTestTraps[i].data[TRAP_EXTDATA_BLST_ITEMUSES] > 0)
        {
            return &sTestTraps[i];
        }
    }
    return NULL;
}

static void LoadTrapListIntoTestTraps(const u8 * raw, int * nextSlot)
{
    const struct TrapData * td = (const struct TrapData *)raw;
    if (td == NULL)
        return;
    while (td->type != TRAP_NONE && *nextSlot < 63)
    {
        if (td->type == TRAP_BALLISTA)
        {
            struct Trap * t = &sTestTraps[(*nextSlot)++];
            memset(t, 0, sizeof(*t));
            t->type = TRAP_BALLISTA;
            t->xPos = td->xPos;
            t->yPos = td->yPos;
            t->extra = td->subtype;
            t->data[TRAP_EXTDATA_BLST_ITEMUSES] = (s8)GetItemMaxUses(td->subtype);
        }
        td++;
    }
}

static void LoadChapterTrapsFromEventGroup(u8 ch)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(ch);
    int slot = 0;
    memset(sTestTraps, 0, sizeof(sTestTraps));
    if (grp == NULL)
        return;
    LoadTrapListIntoTestTraps((const u8 *)grp->traps, &slot);
    if ((gPlaySt.chapterStateBits & PLAY_FLAG_HARD) != 0)
        LoadTrapListIntoTestTraps((const u8 *)grp->extraTrapsInHard, &slot);
}

int GetBallistaItemAt(int xPos, int yPos)
{
    struct Trap * t = FindActiveBallistaTrapAt(xPos, yPos);
    if (t == NULL)
        return 0;
    return (int)t->extra | ((int)(u8)t->data[TRAP_EXTDATA_BLST_ITEMUSES] << 8);
}
int GetUnitSupportBonuses(struct Unit * unit, struct SupportBonuses * bonuses)
{
    (void)unit;
    if (bonuses != NULL) memset(bonuses, 0, sizeof(*bonuses));
    return 0;
}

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
static int SimConvoyAddItem(u16 item, int simFlags);

static const EventListScr * TestGetChapterLocationEvents(u8 ch)
{
    const struct ChapterEventGroup * grp;
    if (sOverrideLocEvents != NULL && ch == sOverrideLocEventsChapter)
        return sOverrideLocEvents;
    grp = GetChapterEventDataPointer(ch);
    return (grp != NULL) ? grp->locationBasedEvents : NULL;
}

static int BuildFilteredLocationEventsWithoutChest(
    u8 ch, s8 omitX, s8 omitY, EventListScr * outBuf, int maxWords)
{
    const EventListScr * src = GetChapterEventDataPointer(ch)->locationBasedEvents;
    int pos = 0;
    int omitted = 0;

    EXPECT(src != NULL && outBuf != NULL && maxWords >= 4);
    while ((src[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(src[0] & 0xFFFFu);
        int skip = 0;
        if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL || cmd == EVT_LIST_CMD_CHES)
        {
            u32 xy = (u32)src[2];
            s8 ex = (s8)(xy & 0xFFu);
            s8 ey = (s8)((xy >> 8) & 0xFFu);
            u8 tcmd = (u8)((xy >> 16) & 0xFFu);
            if (tcmd == TILE_COMMAND_CHEST && ex == omitX && ey == omitY)
            {
                skip = 1;
                omitted++;
            }
        }
        if (!skip)
        {
            EXPECT(pos + 3 < maxWords);
            outBuf[pos + 0] = src[0];
            outBuf[pos + 1] = src[1];
            outBuf[pos + 2] = src[2];
            pos += 3;
        }
        src += 3;
    }
    outBuf[pos] = 0;
    return omitted;
}

bool __wrap_Grado_TryDispatchScriptedChest(s8 x, s8 y)
{
    if (sSuppressChestDispatch
        && gPlaySt.chapterIndex == sSuppressChestDispatchCh
        && x == sSuppressChestDispatchX
        && y == sSuppressChestDispatchY)
    {
        return FALSE;
    }
    if (__real_Grado_TryDispatchScriptedChest(x, y))
    {
        sRealScriptedChestDispatches++;
        return TRUE;
    }
    return FALSE;
}

void CallEvent(const u16 * ev, u8 t)
{
    (void)t;
    sCallEventCount++;
    sLastCalledEvent = ev;
    if (sDispatchCallEvent && ev != NULL)
        RunEventScr((const EventScr *)ev, sActiveExecTrace);
}
void CallGameOverEvent(void) {}
void SetEventId_08083D80(int eid) { SetFlag(eid); }
s8 GetEventTriggerState(u16 eid) { return CheckFlag(eid) ? 1 : 0; }
void SetCursorMapPosition(int x, int y) { gBmSt.playerCursor.x = (s16)x; gBmSt.playerCursor.y = (s16)y; }
int GetMapChangeIdAt(int x, int y) { (void)x; (void)y; return -1; }
void CallTileChangeEvent(u16 id) { (void)id; }
void CallChestOpeningEvent(u16 id, u16 item)
{
    (void)id;
    (void)item;
    sVanillaChestOpeningCalls++;
}

/* Faithful 64-bit host counterpart to src/eventinfo.c::StartAvailableTileEvent:
 * handles vanilla TILE_COMMAND_CHEST strictly via CallChestOpeningEvent (NEVER CallEvent on
 * EventScr bytecode) so an unregistered scripted chest falls back to vanilla chest handling
 * and cannot execute its EventScr reward script. */
void GradoNative_StartAvailableTileEvent(s8 x, s8 y)
{
    const EventListScr * p = TestGetChapterLocationEvents(gPlaySt.chapterIndex);

    if (p == NULL || GetBattleMapKind() == BATTLEMAP_KIND_SKIRMISH)
        return;

    while ((p[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(p[0] & 0xFFFFu);
        u16 flag = (u16)((p[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL || cmd == EVT_LIST_CMD_CHES
            || cmd == EVT_LIST_CMD_DOOR || cmd == EVT_LIST_CMD_SHOP)
        {
            u32 xy = (u32)p[2];
            s8 ex = (s8)(xy & 0xFFu);
            s8 ey = (s8)((xy >> 8) & 0xFFu);
            u8 tcmd = (u8)((xy >> 16) & 0xFFu);
            if (ex == x && ey == y && (flag == 0 || !CheckFlag(flag)))
            {
                if (tcmd == TILE_COMMAND_CHEST)
                {
                    u16 givenItem = (cmd == EVT_LIST_CMD_CHES) ? (u16)(p[1] & 0xFFFFu) : 0u;
                    CallChestOpeningEvent((u16)GetMapChangeIdAt(x, y), givenItem);
                    if (flag != 0)
                        SetFlag(flag);
                }
                else if (tcmd == TILE_COMMAND_VISIT || tcmd == TILE_COMMAND_SEIZE)
                {
                    if (flag != 0)
                        SetFlag(flag);
                    if (p[1] != 0 && p[1] != EVENT_NOSCRIPT)
                        CallEvent((const u16 *)(uintptr_t)p[1], EV_EXEC_CUTSCENE);
                }
                else if (tcmd == TILE_COMMAND_DOOR || tcmd == TILE_COMMAND_BRIDGE)
                {
                    if (flag != 0)
                        SetFlag(flag);
                    if (p[1] != 0 && p[1] != EVENT_NOSCRIPT)
                        CallEvent((const u16 *)(uintptr_t)p[1], EV_EXEC_CUTSCENE);
                }
                return;
            }
        }
        p += 3;
    }
}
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
void InitTargets(int x, int y) { (void)x; (void)y; sTestSelectTargetCount = 0; }
void AddTarget(int x, int y, int u, int t) { (void)x; (void)y; (void)u; (void)t; sTestSelectTargetCount++; }
int GetSelectTargetCount(void) { return sTestSelectTargetCount; }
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
void MakeTargetListForPick(struct Unit * u)
{
    InitTargets(u ? u->xPos : 0, u ? u->yPos : 0);
    if (u != NULL && u->xPos >= 0 && u->xPos < gBmMapSize.x
        && u->yPos >= 0 && u->yPos < gBmMapSize.y
        && gBmMapTerrain[u->yPos][u->xPos] == TERRAIN_CHEST_FULL
        && IsThereClosedChestAt(u->xPos, u->yPos))
    {
        AddTarget(u->xPos, u->yPos, TERRAIN_CHEST_FULL, 0);
    }
}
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
void RefreshUnitSprites(void) {}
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
                 || op == EV_CMD_BGMCHANGE_12 || op == EV_CMD_FADE || op == EV_CMD_SETTEXTTYPE
                 || op == EV_CMD_STALL || op == EV_CMD_CAMERACONTROL || op == EV_CMD_DISPLAYCURSOR
                 || op == EV_CMD_EARTHQUAKE || op == EV_CMD_SHOWBG || op == EV_CMD_CLEARSCREEN)
        {
            if ((op == EV_CMD_CAMERACONTROL
                    && (sub == EVSUBCMD_CAMERA_CHAR || sub == EVSUBCMD_CAMERA2_CHAR))
                || (op == EV_CMD_DISPLAYCURSOR
                    && (sub == EVSUBCMD_CURSOR_UNIT || sub == EVSUBCMD_CURSOR_FLASHING_UNIT)))
            {
                struct Unit * target = GetUnitFromCharId((int)(s16)arg0);
                EXPECT(target != NULL
                    && (target->state & (US_DEAD | US_NOT_DEPLOYED)) == 0
                    && target->curHP > 0);
            }
            p += words;
        }
        else if (op == EV_CMD_CHECKSTATE && sub == EVSUBCMD_CHECK_ALIVE)
        {
            struct Unit * target = GetUnitFromCharId((int)(s16)arg0);
            gEventSlots[EVT_SLOT_C] = (target != NULL
                && (target->state & (US_DEAD | US_NOT_DEPLOYED)) == 0
                && target->curHP > 0) ? 1u : 0u;
            p += words;
        }
        else if (op == EV_CMD_TILE_CHANGE && sub == EVSUBCMD_TILECHANGE)
        {
            const struct MapChange * mc = (const struct MapChange *)GetChapterMapChangesPointer(gPlaySt.chapterIndex);
            const u8 * lut = (gPlaySt.chapterIndex < 22)
                ? GradoM9_GetTileConfigTerrainLut(gGradoM9ChapterTerrains[gPlaySt.chapterIndex].tileConfigId)
                : NULL;
            EXPECT(mc != NULL);
            EXPECT(lut != NULL);
            while (mc->id >= 0)
            {
                if ((u16)mc->id == arg0)
                {
                    const u16 * tiles = (const u16 *)mc->data;
                    int ix, iy;
                    EXPECT(tiles != NULL);
                    for (iy = 0; iy < mc->ySize; iy++)
                    {
                        for (ix = 0; ix < mc->xSize; ix++)
                        {
                            int tx = mc->xOrigin + ix;
                            int ty = mc->yOrigin + iy;
                            u16 tileVal = tiles[iy * mc->xSize + ix];
                            u16 lutIdx = (u16)(tileVal >> 2);
                            if (tileVal != 0 && tx >= 0 && tx < gBmMapSize.x && ty >= 0 && ty < gBmMapSize.y && lutIdx < 1024)
                                sTestBmMapTerrainRows[ty][tx] = lut[lutIdx];
                        }
                    }
                    break;
                }
                mc++;
            }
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
            u16 newItem = (u16)MakeNewItem(itemId);
            struct Unit * target = (pid == (s16)CHAR_EVT_ACTIVE_UNIT)
                ? gActiveUnit
                : GetUnitFromCharId((int)pid);
            EXPECT(target != NULL);
            if (UnitAddItem(target, newItem) == FALSE)
                EXPECT(SimConvoyAddItem(newItem, 0) == 1);
            if (tr != NULL && tr->itemsGivenCount < 32)
                tr->itemsGiven[tr->itemsGivenCount++] = itemId;
            p += words;
        }
        else if (op == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTOMAIN)
        {
            s16 pid = (s16)arg0;
            struct Unit * target = (pid == (s16)CHAR_EVT_ACTIVE_UNIT)
                ? gActiveUnit
                : GetUnitFromCharId((int)pid);
            EXPECT(target != NULL && UNIT_FACTION(target) == FACTION_BLUE);
            gPlaySt.partyGoldAmount += gEventSlots[EVT_SLOT_3];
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
        else if (op == EV_CMD_MOVEUNIT || op == EV_CMD_ENUN
                 || op == EV_CMD_DISPLAYCURSOR || op == EV_CMD_MOVE_CURSOR
                 || op == EV_CMD_STALL)
        {
            p += words;
        }
        else if (op == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC2)
        {
            if (tr != NULL)
            {
                tr->hitMnc2++;
                tr->mnc2Dest = arg0;
            }
            p += words;
        }
        else if (op == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC4)
        {
            if (tr != NULL)
                tr->hitMnc4++;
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

static void LoadChapterTerrain(u8 chapterIndex)
{
    int x, y;
    memset(sTestBmMapTerrainRows, TERRAIN_PLAINS, sizeof(sTestBmMapTerrainRows));
    for (y = 0; y < 34; y++)
        sTestBmMapUnitPtrs[y] = &sTestBmMapUnitRows[y][1];
    gBmMapUnit = &sTestBmMapUnitPtrs[1];
    for (y = 0; y < 32; y++)
        sTestBmMapTerrainPtrs[y] = sTestBmMapTerrainRows[y];
    if (chapterIndex < 22)
    {
        const struct GradoM9ChapterTerrain * ct = &gGradoM9ChapterTerrains[chapterIndex];
        gBmMapSize.x = ct->width;
        gBmMapSize.y = ct->height;
        for (y = 0; y < ct->height && y < 32; y++)
            for (x = 0; x < ct->width && x < 32; x++)
                sTestBmMapTerrainRows[y][x] = ct->tiles[y][x];
    }
    else
    {
        gBmMapSize.x = 20;
        gBmMapSize.y = 15;
    }
}

/* Host test environment setup */
static void ResetWorld(u8 chapterIndex, u8 hardBit, u8 controller)
{
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gArenaState, 0, sizeof(gArenaState));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(&gGMData, 0, sizeof(gGMData));
    memset(&gActionData, 0, sizeof(gActionData));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(sTestBmMapUnitRows, 0, sizeof(sTestBmMapUnitRows));
    memset(sTestConvoyItems, 0, sizeof(sTestConvoyItems));
    LoadChapterTerrain(chapterIndex);
    gPlaySt.chapterIndex = chapterIndex;
    gPlaySt.chapterStateBits = hardBit;
    LoadChapterTrapsFromEventGroup(chapterIndex);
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
    memset(&gBattleStats, 0, sizeof(gBattleStats));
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
    out->index = FACTION_BLUE + 1;
    {
        int r;
        int isPromoted = (out->pClassData->attributes & CA_PROMOTED) != 0;
        for (r = 0; r < 8; r++)
        {
            u8 rnk = out->pClassData->baseRanks[r];
            if (cd->baseRanks[r] > rnk)
                rnk = cd->baseRanks[r];
            /* Promoted anchor units hold at most A-rank (never S-rank +5 Hit bonus) so
             * Silver/Elfire/Divine anchor weapons pass CanUnitUseWeapon cleanly. */
            if (isPromoted && out->pClassData->baseRanks[r] > 0 && rnk < WPN_EXP_A)
                rnk = WPN_EXP_A;
            out->ranks[r] = rnk;
        }
    }
}

/* Place an attacker on an authentic walkable tile of the chapter's decoded map
 * at exact Manhattan distance `range` from `foe` (preferring 0-avoid plain/road tiles
 * so anchor checks never artificially inflate attacker Avoid). */
static void PlaceAttackerAtRange(struct Unit * actor, const struct Unit * foe, int range)
{
    int dx, dy;
    int bestX = -1, bestY = -1, bestScore = 10000;
    const s8 * movCost = (actor->pClassData != NULL) ? actor->pClassData->pMovCostTable[0] : NULL;

    for (dy = -range; dy <= range; dy++)
    {
        for (dx = -range; dx <= range; dx++)
        {
            int ax, ay, terrain, cost, avo, score;
            if ((dx < 0 ? -dx : dx) + (dy < 0 ? -dy : dy) != range)
                continue;
            ax = foe->xPos + dx;
            ay = foe->yPos + dy;
            if (ax < 0 || ay < 0 || ax >= gBmMapSize.x || ay >= gBmMapSize.y)
                continue;
            terrain = gBmMapTerrain[ay][ax];
            if (terrain == TERRAIN_NONE || terrain >= EXPANSION_TERRAIN_MAX)
                continue;
            cost = (movCost != NULL) ? (int)ExpansionTerrain_GetMoveCost(movCost, terrain) : 1;
            if (cost <= 0 || cost >= 20)
                continue;
            avo = ExpansionTerrain_GetAvoid(actor->pClassData->pTerrainAvoidLookup, terrain);
            score = avo * 10 + cost;
            if (score < bestScore)
            {
                bestScore = score;
                bestX = ax;
                bestY = ay;
            }
        }
    }
    if (bestX < 0)
    {
        bestX = (foe->xPos > 0) ? (foe->xPos - 1) : (foe->xPos + 1);
        bestY = foe->yPos;
    }
    actor->xPos = (s8)bestX;
    actor->yPos = (s8)bestY;
}

/* Linked production src/bmbattle.c battle-stat calculation using REAL decoded map terrain
 * in gBmMapTerrain[y][x], REAL weapon triangle rules, and REAL class terrain lookup tables! */
static void ComputeProductionBattleStats(
    struct Unit * actor, int actorSlot, struct Unit * target, int range,
    struct BattleUnit * outActor, struct BattleUnit * outTarget)
{
    EXPECT(actor != NULL && target != NULL);
    if (actorSlot == BU_ISLOT_BALLISTA)
    {
        EXPECT((UNIT_CATTRIBUTES(actor) & CA_BALLISTAE) != 0);
        EXPECT(GetBallistaItemAt(actor->xPos, actor->yPos) != 0);
    }
    else
    {
        EXPECT(actorSlot >= 0 && actorSlot < UNIT_ITEM_COUNT);
        EXPECT(CanUnitUseWeapon(actor, actor->items[actorSlot]) == TRUE);
    }
    EXPECT(target->xPos >= 0 && target->xPos < gBmMapSize.x
        && target->yPos >= 0 && target->yPos < gBmMapSize.y);

    memset(&gBattleStats, 0, sizeof(gBattleStats));
    gBattleStats.config = (actorSlot == BU_ISLOT_BALLISTA)
        ? (BATTLE_CONFIG_SIMULATE | BATTLE_CONFIG_BALLISTA)
        : BATTLE_CONFIG_SIMULATE;
    gBattleStats.range = (u8)range;

    InitBattleUnit(&gBattleActor, actor);
    InitBattleUnit(&gBattleTarget, target);

    SetBattleUnitWeapon(&gBattleActor, actorSlot);
    SetBattleUnitWeapon(&gBattleTarget, BU_ISLOT_AUTO);

    BattleInitTargetCanCounter();
    BattleApplyWeaponTriangleEffect(&gBattleActor, &gBattleTarget);

    SetBattleUnitTerrainBonusesAuto(&gBattleActor);
    SetBattleUnitTerrainBonusesAuto(&gBattleTarget);

    ComputeBattleUnitStats(&gBattleActor, &gBattleTarget);
    ComputeBattleUnitStats(&gBattleTarget, &gBattleActor);

    ComputeBattleUnitEffectiveStats(&gBattleActor, &gBattleTarget);
    ComputeBattleUnitEffectiveStats(&gBattleTarget, &gBattleActor);

    if (outActor != NULL) *outActor = gBattleActor;
    if (outTarget != NULL) *outTarget = gBattleTarget;
}

static int PickWeaponAttackRange(u16 item)
{
    if (IsItemCoveringRange(item, 1))
        return 1;
    if (IsItemCoveringRange(item, 2))
        return 2;
    return GetItemMinRange(item);
}

static void EvalAnchorWeaponMatchup(
    struct Unit * atk, u16 itemId, struct Unit * foe,
    int * outHit, int * outDmg, int * outAtkAS, int * outFoeAS,
    struct BattleUnit * outFoeBu)
{
    struct BattleUnit aBu, tBu;
    int range;
    atk->items[0] = (u16)MakeNewItem(itemId);
    atk->items[1] = 0;
    EXPECT(CanUnitUseWeapon(atk, atk->items[0]) == TRUE);
    range = PickWeaponAttackRange(atk->items[0]);
    PlaceAttackerAtRange(atk, foe, range);
    ComputeProductionBattleStats(atk, 0, foe, range, &aBu, &tBu);
    *outHit = aBu.battleEffectiveHitRate;
    *outDmg = (aBu.battleAttack > tBu.battleDefense) ? (aBu.battleAttack - tBu.battleDefense) : 0;
    if (outAtkAS != NULL) *outAtkAS = aBu.battleSpeed;
    if (outFoeAS != NULL) *outFoeAS = tBu.battleSpeed;
    if (outFoeBu != NULL) *outFoeBu = tBu;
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
    int nextMandatoryCh;
    int nextOptionalCh;
} kChapters[22] = {
    { CHAPTER_L_PROLOGUE,     "CH-00",    GradoCh00_InitOpeningState,  3, 1500, 0, CHAPTER_L_1,           -1 },
    { CHAPTER_L_1,            "CH-01",    GradoCh01_InitOpeningState,  6, 1500, 0, CHAPTER_L_2,           -1 },
    { CHAPTER_L_2,            "CH-02",    GradoCh02_InitOpeningState,  7, 2000, 0, CHAPTER_L_3,           -1 },
    { CHAPTER_L_3,            "CH-03",    GradoCh03_InitOpeningState,  7, 1500, 0, CHAPTER_L_4,           -1 },
    { CHAPTER_L_4,            "CH-04",    GradoCh04_InitOpeningState,  8, 2000, 0, GRADO_CHAPTER_CH05,    -1 },
    { GRADO_CHAPTER_CH05,     "CH-05",    GradoCh05_InitOpeningState,  8, 2500, 0, GRADO_CHAPTER_CH06,    GRADO_CHAPTER_CH05X },
    { GRADO_CHAPTER_CH05X,    "CH-05X",   GradoCh05x_InitOpeningState, 6, 1000, 1, GRADO_CHAPTER_CH06,    -1 },
    { GRADO_CHAPTER_CH06,     "CH-06",    GradoCh06_InitOpeningState,  8, 2000, 0, GRADO_CHAPTER_CH07,    -1 },
    { GRADO_CHAPTER_CH07,     "CH-07",    GradoCh07_InitOpeningState,  8, 2000, 0, GRADO_CHAPTER_CH08,    -1 },
    { GRADO_CHAPTER_CH08,     "CH-08",    GradoCh08_InitOpeningState,  9, 3000, 0, GRADO_CHAPTER_CH09,    -1 },
    { GRADO_CHAPTER_CH09,     "CH-09",    GradoCh09_InitOpeningState,  9, 1500, 0, GRADO_CHAPTER_CH10,    -1 },
    { GRADO_CHAPTER_CH10,     "CH-10",    GradoCh10_InitOpeningState,  9, 2000, 0, GRADO_CHAPTER_CH11,    -1 },
    { GRADO_CHAPTER_CH11,     "CH-11",    GradoCh11_InitOpeningState, 10, 2000, 0, GRADO_CHAPTER_CH12,    -1 },
    { GRADO_CHAPTER_CH12,     "CH-12",    GradoCh12_InitOpeningState, 10, 2500, 0, GRADO_CHAPTER_CH13,    -1 },
    { GRADO_CHAPTER_CH13,     "CH-13",    GradoCh13_InitOpeningState, 10, 2000, 0, GRADO_CHAPTER_CH14,    -1 },
    { GRADO_CHAPTER_CH14,     "CH-14",    GradoCh14_InitOpeningState, 10, 2500, 0, GRADO_CHAPTER_CH15,    -1 },
    { GRADO_CHAPTER_CH15,     "CH-15",    GradoCh15_InitOpeningState, 11, 2000, 0, GRADO_CHAPTER_CH16,    -1 },
    { GRADO_CHAPTER_CH16,     "CH-16",    GradoCh16_InitOpeningState, 11, 3000, 0, GRADO_CHAPTER_CH17,    -1 },
    { GRADO_CHAPTER_CH17,     "CH-17",    GradoCh17_InitOpeningState, 11, 3000, 0, GRADO_CHAPTER_CH18,    -1 },
    { GRADO_CHAPTER_CH18,     "CH-18",    GradoCh18_InitOpeningState, 12, 2000, 0, GRADO_CHAPTER_CHFINAL, GRADO_CHAPTER_CH18X },
    { GRADO_CHAPTER_CH18X,    "CH-18X",   GradoCh18x_InitOpeningState,10, 1500, 1, GRADO_CHAPTER_CHFINAL, -1 },
    { GRADO_CHAPTER_CHFINAL,  "CH-FINAL", GradoChFinal_InitOpeningState,12,  0, 0, -1,                    -1 },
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
    EXPECT(gPlaySt.partyGoldAmount == 1500u);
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
        envoy->xPos = 21;
        envoy->yPos = 7;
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

    /* Exact neutral anchor alignment (CH-00 starts with 1,500G -> CH-18 42,300G, CH-FINAL 43,800G) */
    EXPECT(outAnchorGold[0] == 1500u);
    EXPECT(outAnchorGold[1] == 6500u);
    EXPECT(outAnchorGold[2] == 11000u);
    EXPECT(outAnchorGold[3] == 19800u);
    EXPECT(outAnchorGold[4] == 25300u);
    EXPECT(outAnchorGold[5] == 32300u);
    EXPECT(outAnchorGold[6] == 37300u);
    EXPECT(sNeutralCh18Gold == 42300u);
    EXPECT(sNeutralFinalGold == 43800u);

    /* Optional CH-05X (-1,000G) + CH-18X (-1,500G) deltas are non-blocking */
    EXPECT(sNeutralFinalGold - sMandatoryOnlyFinalGold == 2500u);
    EXPECT(sMandatoryOnlyFinalGold == 41300u);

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
        EXPECT(sumFull == 3 && sumLim == 6 && sumSeal == 6);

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

        /* MED REFUSE: 0G, Vendor CLOSED (MENU_DISABLED w/ closed help), CH-16 HP 16 w/ MEDNET_WEAK, Med NPC CANCELLED, MED_REFUSE endings */
        ResetWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_REFUSE);
        gMedRef = gPlaySt.partyGoldAmount;
        shopRef = GradoCh15_IsShopOpen();
        {
            struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            am->xPos = 4; am->yPos = 2; am->state &= ~US_HAS_MOVED; gActiveUnit = am;
            sTestBmMapTerrainRows[2][4] = TERRAIN_VENDOR;
            EXPECT(VendorCommandUsability(NULL, 0) == MENU_DISABLED);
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
        { CHAPTER_L_PROLOGUE,    "A:CH-00",    3,  1500,  1500, GRADO_CHAR_AMELIA,  CLASS_RECRUIT,      1,  0,                 0,  ITEM_LANCE_SLIM,   GRADO_CHAR_DUESSEL, CLASS_GREAT_KNIGHT, 8,  0,                 0,  ITEM_SWORD_STEEL },
        { CHAPTER_L_3,           "B:CH-03",    7,  6000,  7000, GRADO_CHAR_CORMAG,  CLASS_WYVERN_RIDER, 9,  0,                 0,  ITEM_LANCE_IRON,   GRADO_CHAR_DUESSEL, CLASS_GREAT_KNIGHT, 9,  0,                 0,  ITEM_SWORD_IRON },
        { GRADO_CHAPTER_CH05,    "C:CH-05",    8, 10500, 11500, GRADO_CHAR_CORMAG,  CLASS_WYVERN_RIDER, 10, 0,                 0,  ITEM_LANCE_IRON,   GRADO_CHAR_DUESSEL, CLASS_GREAT_KNIGHT, 10, 0,                 0,  ITEM_SWORD_IRON },
        { GRADO_CHAPTER_CH08,    "D:CH-08",    9, 18500, 20500, GRADO_CHAR_GERIK,   CLASS_MERCENARY,    12, 0,                 0,  ITEM_SWORD_IRON,   GRADO_CHAR_CORMAG,  CLASS_WYVERN_RIDER, 12, 0,                 0,  ITEM_LANCE_IRON },
        { GRADO_CHAPTER_CH11,    "E:CH-11",   10, 24000, 26500, GRADO_CHAR_GERIK,   CLASS_HERO,         2,  CLASS_MERCENARY,   16, ITEM_SWORD_STEEL,  GRADO_CHAR_CORMAG,  CLASS_WYVERN_LORD,  2,  CLASS_WYVERN_RIDER,16, ITEM_LANCE_IRON },
        { GRADO_CHAPTER_CH14,    "F:CH-14",   10, 31000, 33500, GRADO_CHAR_GERIK,   CLASS_HERO,         5,  CLASS_MERCENARY,   18, ITEM_SWORD_SILVER, GRADO_CHAR_CORMAG,  CLASS_WYVERN_LORD,  5,  CLASS_WYVERN_RIDER,18, ITEM_LANCE_SILVER },
        { GRADO_CHAPTER_CH16,    "G:CH-16",   11, 36000, 38500, GRADO_CHAR_GERIK,   CLASS_HERO,         8,  CLASS_MERCENARY,   18, ITEM_SWORD_SILVER, GRADO_CHAR_CORMAG,  CLASS_WYVERN_LORD,  8,  CLASS_WYVERN_RIDER,18, ITEM_LANCE_SILVER },
        { GRADO_CHAPTER_CHFINAL, "H:CH-FINAL",12, 42000, 45000, GRADO_CHAR_GERIK,   CLASS_HERO,         14, CLASS_MERCENARY,   20, ITEM_SWORD_SILVER, GRADO_CHAR_CORMAG,  CLASS_WYVERN_LORD,  14, CLASS_WYVERN_RIDER,20, ITEM_LANCE_SILVER },
    };
    int a, i;

    /* Verify decoded .mar / .tmx terrain tables across BOTH TileConfiguration10 (CH-00, CH-02)
     * and TileConfiguration1 (CH-FINAL) before evaluating anchor combat stats. */
    EXPECT(gGradoM9ChapterTerrains[CHAPTER_L_PROLOGUE].tiles[5][14] == TERRAIN_PILLAR);
    EXPECT(gGradoM9ChapterTerrains[CHAPTER_L_2].tiles[1][14] == TERRAIN_THRONE);
    EXPECT(gGradoM9ChapterTerrains[GRADO_CHAPTER_CHFINAL].tiles[2][14] == TERRAIN_PILLAR);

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
            int hit1 = 0, dmg1 = 0, as1 = 0, hit2 = 0, dmg2 = 0, as2 = 0;
            int hit3 = 0, dmg3 = 0, as3 = 0, hit, dmg, atkAS, foeAS = 0;
            struct BattleUnit foeBu;
            u16 axeWpn = (a >= 5) ? ITEM_AXE_SILVER : ITEM_AXE_IRON;
            if (foe == NULL || foe->pCharacterData == NULL || (foe->state & US_DEAD))
                continue;
            enemyCount++;
            EvalAnchorWeaponMatchup(&attacker,    kAnchors[a].weaponItem, foe, &hit1, &dmg1, &as1, &foeAS, &foeBu);
            EvalAnchorWeaponMatchup(&altAttacker, kAnchors[a].altWeapon,  foe, &hit2, &dmg2, &as2, NULL, NULL);
            hit = hit1; dmg = dmg1; atkAS = as1;
            if (hit2 > hit && dmg2 > 0) { hit = hit2; dmg = dmg2; atkAS = as2; }
            /* Complete physical weapon triangle: Sword/Lance + Axe (Hero Gerik / GK Duessel).
             * Check both accurate Iron Axe (75 Hit) and high-Mt Silver Axe (70 Hit) when usable! */
            if (CanUnitUseWeapon(&attacker, MakeNewItem(axeWpn)) == TRUE)
            {
                EvalAnchorWeaponMatchup(&attacker, axeWpn, foe, &hit3, &dmg3, &as3, NULL, NULL);
                if (hit3 > hit && dmg3 > 0) { hit = hit3; dmg = dmg3; atkAS = as3; }
            }
            if (axeWpn != ITEM_AXE_IRON && CanUnitUseWeapon(&attacker, MakeNewItem(ITEM_AXE_IRON)) == TRUE)
            {
                EvalAnchorWeaponMatchup(&attacker, ITEM_AXE_IRON, foe, &hit3, &dmg3, &as3, NULL, NULL);
                if (hit3 > hit && dmg3 > 0) { hit = hit3; dmg = dmg3; atkAS = as3; }
            }
            if (hit < sMinAnchorHitPct) sMinAnchorHitPct = hit;
            if (dmg < sMinAnchorDmg) sMinAnchorDmg = dmg;
            if (hit < 75 || dmg <= 0)
                fprintf(stderr, "ANCHOR %s: foe char=0x%02X cls=0x%02X pos=(%d,%d) terr=%d(+%davo,+%ddef) lv=%d spd=%d lck=%d def=%d item=0x%02X -> hit=%d dmg=%d atkAS=%d foeAS=%d\n",
                    kAnchors[a].label, foe->pCharacterData->number, foe->pClassData->number,
                    foe->xPos, foe->yPos, foeBu.terrainId, foeBu.terrainAvoid, foeBu.terrainDefense,
                    foe->level, foe->spd, foe->lck, foe->def, foe->items[0] & 0xFF, hit, dmg, atkAS, foeAS);
            EXPECT(hit >= 75);
            EXPECT(dmg > 0);
            if ((hit1 >= 75 && dmg1 > 0 && as1 >= foeAS + 4)
                || (hit2 >= 75 && dmg2 > 0 && as2 >= foeAS + 4)
                || (atkAS >= foeAS + 4))
                doubledAny = 1;
        }
        EXPECT(enemyCount > 0);
        /* At early/mid/late non-final anchors, frontline doubles at least one slower enemy */
        if (a <= 5)
            EXPECT(doubledAny == 1);

        sAnchorsVerified++;
    }

    /* Anchor H: Explicit non-legendary BOSS-DREAM clearability check (Normal & Hard!)
     * Evaluated through REAL linked src/bmbattle.c on CHFINAL.mar's decoded (10,2)
     * Dark Sanctuary TERRAIN_PILLAR (+20 Avoid, +1 Defense) — ZERO Garm or Gleipnir required! */
    {
        int mode;
        for (mode = 1; mode <= 2; mode++) /* Normal, Hard */
        {
            struct Unit * dream;
            struct Unit physAttacker, magAttacker, ameliaPaladin;
            struct BattleUnit dreamBuPhys, dreamBuMag, dreamBuAm;
            int hitPhys, dmgPhys, hitMag, dmgMag, hitAm, dmgAm;

            ResetWorld(GRADO_CHAPTER_CHFINAL, mode == 2 ? PLAY_FLAG_HARD : 0, 1);
            GradoChFinal_InitOpeningState();
            dream = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
            EXPECT(dream != NULL);
            EXPECT(dream->xPos == 14 && dream->yPos == 2);
            EXPECT(gBmMapTerrain[dream->yPos][dream->xPos] == TERRAIN_PILLAR);
            if (mode == 1)
                EXPECT(dream->maxHP == 72 && dream->pow == 24 && dream->def == 22 && dream->res == 22);
            else
                EXPECT(dream->maxHP == 78 && dream->pow == 26 && dream->def == 24 && dream->res == 24);

            BuildExpectedPartyUnit(&physAttacker, GRADO_CHAR_GERIK, CLASS_HERO, 14, CLASS_MERCENARY, 20);
            BuildExpectedPartyUnit(&magAttacker,  GRADO_CHAR_SALEH, CLASS_SAGE, 14, 0, 0);
            /* Amelia is a 3-tier Trainee (Recruit Lv1->10 -> Cavalier F Lv1->20 -> Paladin F Lv1->14):
             * build her authentic 3-tier expected stats from gCharacterData + gClassData promotion gains. */
            {
                const struct CharacterData * cd = GetCharacterData(GRADO_CHAR_AMELIA);
                const struct ClassData * c0 = GetClassData(CLASS_RECRUIT);
                const struct ClassData * c1 = GetClassData(CLASS_CAVALIER_F);
                const struct ClassData * c2 = GetClassData(CLASS_PALADIN_F);
                int totalGains = 9 + 19 + 13; /* Lv1->10 Recruit + Lv1->20 Cav F + Lv1->14 Paladin F */
                int r;
                memset(&ameliaPaladin, 0, sizeof(ameliaPaladin));
                ameliaPaladin.pCharacterData = cd;
                ameliaPaladin.pClassData = c2;
                ameliaPaladin.index = FACTION_BLUE + 1;
                ameliaPaladin.level = 14;
                ameliaPaladin.maxHP = (s8)ClampStat(c0->baseHP + cd->baseHP + (cd->growthHP * totalGains) / 100 + c1->promotionHp + c2->promotionHp, 1, c2->maxHP);
                ameliaPaladin.curHP = ameliaPaladin.maxHP;
                ameliaPaladin.pow   = (s8)ClampStat(c0->basePow + cd->basePow + (cd->growthPow * totalGains) / 100 + c1->promotionPow + c2->promotionPow, 1, c2->maxPow);
                ameliaPaladin.skl   = (s8)ClampStat(c0->baseSkl + cd->baseSkl + (cd->growthSkl * totalGains) / 100 + c1->promotionSkl + c2->promotionSkl, 1, c2->maxSkl);
                ameliaPaladin.spd   = (s8)ClampStat(c0->baseSpd + cd->baseSpd + (cd->growthSpd * totalGains) / 100 + c1->promotionSpd + c2->promotionSpd, 1, c2->maxSpd);
                ameliaPaladin.def   = (s8)ClampStat(c0->baseDef + cd->baseDef + (cd->growthDef * totalGains) / 100 + c1->promotionDef + c2->promotionDef, 0, c2->maxDef);
                ameliaPaladin.res   = (s8)ClampStat(c0->baseRes + cd->baseRes + (cd->growthRes * totalGains) / 100 + c1->promotionRes + c2->promotionRes, 0, c2->maxRes);
                ameliaPaladin.lck   = (s8)ClampStat(cd->baseLck + (cd->growthLck * totalGains) / 100, 0, 30);
                for (r = 0; r < 8; r++)
                    ameliaPaladin.ranks[r] = (c2->baseRanks[r] > 0) ? WPN_EXP_A : 0;
            }

            /* Non-legendary weapons: Silver Sword (Gerik), Divine Light magic (Saleh's own join tome,
             * with real Light > Dark WTA against Naglfar), and Paladin Amelia (Silver Lance on Normal,
             * accurate Silver Sword on Hard against +20 Avo Castle Gate)! */
            EvalAnchorWeaponMatchup(&physAttacker,  ITEM_SWORD_SILVER, dream, &hitPhys, &dmgPhys, NULL, NULL, &dreamBuPhys);
            EvalAnchorWeaponMatchup(&magAttacker,   ITEM_LIGHT_DIVINE, dream, &hitMag,  &dmgMag,  NULL, NULL, &dreamBuMag);
            EvalAnchorWeaponMatchup(&ameliaPaladin,
                (mode == 2) ? ITEM_SWORD_SILVER : ITEM_LANCE_SILVER,
                dream, &hitAm, &dmgAm, NULL, NULL, &dreamBuAm);

            /* Prove real CHFINAL.mar Dark Sanctuary TERRAIN_PILLAR bonuses (+20 Avo, +1 Def) were applied! */
            EXPECT(dreamBuPhys.terrainId == TERRAIN_PILLAR);
            EXPECT(dreamBuPhys.terrainAvoid == 20 && dreamBuPhys.terrainDefense == 1);
            EXPECT(dreamBuPhys.battleDefense == dream->def + 1);
            EXPECT(dreamBuMag.terrainId == TERRAIN_PILLAR && dreamBuMag.terrainAvoid == 20);
            EXPECT(dreamBuAm.terrainId == TERRAIN_PILLAR && dreamBuAm.battleDefense == dream->def + 1);

            if (hitPhys < 75 || dmgPhys <= 0 || hitMag < 75 || dmgMag <= 0 || hitAm < 75 || dmgAm <= 0)
                fprintf(stderr, "BOSS-DREAM mode=%d (terr=%d +%davo +%ddef): phys=%d%%/%d mag=%d%%/%d am=%d%%/%d\n",
                    mode, dreamBuPhys.terrainId, dreamBuPhys.terrainAvoid, dreamBuPhys.terrainDefense,
                    hitPhys, dmgPhys, hitMag, dmgMag, hitAm, dmgAm);

            EXPECT(hitPhys >= 75 && dmgPhys > 0);
            EXPECT(hitMag  >= 75 && dmgMag  > 0);
            EXPECT(hitAm   >= 75 && dmgAm   > 0);

            if (mode == 1)
            {
                sBossDreamTerrainId    = dreamBuPhys.terrainId;
                sBossDreamTerrainAvoid = dreamBuPhys.terrainAvoid;
                sBossDreamTerrainDef   = dreamBuPhys.terrainDefense;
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
        /* All 16 scaled chapters CH-05X..CH-FINAL must spawn >= 2 HardExtra enemies on Hard. */
        if (ch >= GRADO_CHAPTER_CH05X)
            EXPECT(cntRed[2] >= cntRed[1] + 2);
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
 * 4. TEST-DIFF-NOGRIND: No-grind world-map policy (DEC-003), exact MNC2
 *    destination & optional-branch validation, deployment-bounded party,
 *    and real linked src/bmbattle.c + src/rng.c combat resolution!
 * ========================================================================= */
struct EndingTransitionScan
{
    int mnc2Count;
    u16 mnc2Dests[8];
    int mnc4Count;
    int hasSelfLoop;
};

static int ScanEndingTransitions(u8 currentCh, const EventScr * scr, struct EndingTransitionScan * out)
{
    int steps = 0;
    if (out == NULL)
        return 0;
    memset(out, 0, sizeof(*out));
    if (scr == NULL)
        return 0;

    while (steps < 2048)
    {
        u16 head = (u16)(scr[0] & 0xFFFFu);
        u16 arg0 = (u16)((scr[0] >> 16) & 0xFFFFu);
        u16 opcode = head >> 8;
        u16 size = (head >> 4) & 0xFu;
        u16 sub = head & 0xFu;
        int words = (size >= 2) ? (int)(size / 2) : 1;

        if (size == 0)
            return 0;

        if (opcode == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC2)
        {
            if (arg0 == currentCh)
                out->hasSelfLoop = 1;
            if (out->mnc2Count < 8)
                out->mnc2Dests[out->mnc2Count] = arg0;
            out->mnc2Count++;
        }
        else if (opcode == EV_CMD_CHANGECHAPTER && sub == EVSUBCMD_MNC4)
        {
            out->mnc4Count++;
        }
        else if (opcode == EV_CMD_END && (sub == EVSUBCMD_ENDA || sub == EVSUBCMD_ENDB))
        {
            return 1;
        }

        scr += words;
        steps++;
    }
    return 0;
}

/* Validate EVERY MNC2(dest) operand word and MNC4 in an ending EventScr:
 * rejects self-loops, wrong destinations, missing branches, and extra unexpected MNC2s. */
static int ValidateEndingTransition(
    u8 currentCh, const EventScr * scr,
    int expectedMandatoryDest, int expectedOptionalDest, int expectMnc4)
{
    struct EndingTransitionScan scan;

    if (!ScanEndingTransitions(currentCh, scr, &scan))
        return 0;
    if (scan.hasSelfLoop)
        return 0;

    if (expectMnc4)
        return (scan.mnc4Count == 1 && scan.mnc2Count == 0) ? 1 : 0;

    if (scan.mnc4Count != 0)
        return 0;

    if (expectedOptionalDest >= 0)
    {
        if (scan.mnc2Count != 2)
            return 0;
        if (scan.mnc2Dests[0] == (u16)expectedMandatoryDest
            && scan.mnc2Dests[1] == (u16)expectedOptionalDest)
            return 1;
        if (scan.mnc2Dests[0] == (u16)expectedOptionalDest
            && scan.mnc2Dests[1] == (u16)expectedMandatoryDest)
            return 1;
        return 0;
    }

    if (scan.mnc2Count != 1)
        return 0;
    return (scan.mnc2Dests[0] == (u16)expectedMandatoryDest) ? 1 : 0;
}

static int FindChapterIndex(u8 ch)
{
    int i;
    for (i = 0; i < 22; i++)
        if (kChapters[i].ch == ch)
            return i;
    return -1;
}

/* =========================================================================
 * 4. TEST-DIFF-NOGRIND:
 *    Chronological 4-phase mandatory-path progression simulation following
 *    REAL MNC2 transitions from CH-00 through CH-FINAL (MNC4) across all
 *    20 mandatory chapters (excluding optional CH-05X / CH-18X and optional
 *    legendaries Garm/Gleipnir), maintaining REAL persistent gUnitArrayBlue
 *    party states (curHP, maxHP, level, exp, stats, ranks[], 5-slot items[])
 *    and REAL sTestConvoyItems durability across chapters:
 *      Phase 1: Opening state, Prep supply, finite reinforcement waves, and
 *               legal deployment-bounded party selection (<= chapterDeployCap,
 *               marking non-deployed blue units US_NOT_DEPLOYED and placing
 *               deployed units on sGradoCh*DeploySlots coordinates)
 *      Phase 2: In-map acquisitions (Talk recruits join active map), chests,
 *               and shopping using ONLY pre-clear partyGoldAmount
 *      Phase 3: REAL linked src/bmbattle.c + src/rng.c seeded combat
 *               (BattleGenerateReal -> BattleUnwind -> BattleRoll2RN/1RN ->
 *               BattleGenerateHitEffects incl. Nosferatu HP drain ->
 *               BattleApplyExpGains -> UpdateUnitFromBattle) on REAL decoded
 *               map terrain, restricted strictly to active deployed units,
 *               with real HP-loss-driven staff/medicine healing
 *      Phase 4: Post-clear rewards, ending choices, and boss withdrawal cleanup
 *    Plus negative controls: wrong/self-loop MNC2 destinations, benched-unit
 *    exclusion, BattleUnwind miss & Nosferatu HP-drain controls, strip healing,
 *    strip gold, unkillable enemy (def/res=99), and strip all usable weapons!
 * ========================================================================= */
#define SIM_FLAG_STRIP_HEALING    (1 << 0)
#define SIM_FLAG_STRIP_GOLD       (1 << 1)
#define SIM_FLAG_UNKILLABLE_ENEMY (1 << 2)
#define SIM_FLAG_STRIP_WEAPONS    (1 << 3)
#define SIM_FLAG_STRIP_KEYS       (1 << 4)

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
    int hpLostTotal;
    int hpLevelUpGapTotal;
    int hpHealedTotal;
    int weaponUsesConsumed;
    int staffUsesConsumed;
    int weaponUsesRemaining;
    int staffUsesRemaining;
    u32 goldEarned;
    u32 goldSpent;
    u32 goldRemaining;
    int anchorsReached;
    int deployCapChaptersEnforced;
    int ch09PreBattleDeployed;
    int missesObserved;
    int hpDrainHitsObserved;
    int shopPurchasesFailed;
    int ch08KrahlFoughtBeforeClear;
    int ch08PostClearRewardsDeferred;
    int chestsOpened;
    int chestsBlockedNoOpener;
    int chestsUnregisteredFallback;
    int lockpickUsesConsumed;
    int lockpickUsesRemaining;
    int reinLockpickUsesRemaining;
    int chestKeyUsesConsumed;
    int roguePicksExecuted;
    u32 chestKeyGoldSpent;
    int chestPromoItemsAcquired;
    int ch04SeparateRouteVerified;
};

static int SimIsPromoItemId(u16 itemId)
{
    return (itemId == ITEM_HEROCREST || itemId == ITEM_KNIGHTCREST
         || itemId == ITEM_ORIONSBOLT || itemId == ITEM_ELYSIANWHIP
         || itemId == ITEM_GUIDINGRING || itemId == ITEM_OCEANSEAL
         || itemId == ITEM_MASTERSEAL);
}

static int SimIsMedicineItemId(u16 itemId)
{
    return (itemId == ITEM_VULNERARY || itemId == ITEM_ELIXIR);
}

static int SimIsHealStaffId(u16 itemId)
{
    return (itemId == ITEM_STAFF_HEAL || itemId == ITEM_STAFF_MEND
         || itemId == ITEM_STAFF_PHYSIC);
}

static int SimIsKeyItemId(u16 itemId)
{
    return (itemId == ITEM_LOCKPICK || itemId == ITEM_CHESTKEY
         || itemId == ITEM_CHESTKEY_BUNDLE);
}

static int SimIsAllowedItem(u16 item, int simFlags)
{
    u16 id = GetItemIndex(item);
    u32 attr;
    if (id == 0 || GetItemUses(item) <= 0)
        return 0;
    /* Deliberately exclude optional legendaries Garm/Gleipnir to prove non-legendary clearability */
    if (id == ITEM_AXE_GARM || id == ITEM_DARK_GLEIPNIR)
        return 0;
    attr = GetItemAttributes(item);
    if ((simFlags & SIM_FLAG_STRIP_HEALING) && ((attr & IA_STAFF) || SimIsMedicineItemId(id)))
        return 0;
    if ((simFlags & SIM_FLAG_STRIP_WEAPONS) && (attr & IA_WEAPON))
        return 0;
    if ((simFlags & SIM_FLAG_STRIP_KEYS) && SimIsKeyItemId(id))
        return 0;
    return 1;
}

static int SimConvoyAddItem(u16 item, int simFlags)
{
    int i;
    if (!SimIsAllowedItem(item, simFlags))
        return 0;
    for (i = 0; i < 200; i++)
    {
        if (sTestConvoyItems[i] == 0)
        {
            sTestConvoyItems[i] = item;
            return 1;
        }
    }
    return 0;
}

static int SimConvoyCountItemId(u16 itemId)
{
    int i, cnt = 0;
    for (i = 0; i < 200; i++)
        if (GetItemIndex(sTestConvoyItems[i]) == itemId && GetItemUses(sTestConvoyItems[i]) > 0)
            cnt++;
    return cnt;
}

static int SimConvoyConsumeItemId(u16 itemId)
{
    int i;
    for (i = 0; i < 200; i++)
    {
        if (GetItemIndex(sTestConvoyItems[i]) == itemId && GetItemUses(sTestConvoyItems[i]) > 0)
        {
            sTestConvoyItems[i] = 0;
            return 1;
        }
    }
    return 0;
}

static void SimStripAllBlueRestrictedItems(int simFlags)
{
    int i, slot;
    if (!(simFlags & (SIM_FLAG_STRIP_HEALING | SIM_FLAG_STRIP_WEAPONS | SIM_FLAG_STRIP_KEYS)))
        return;
    for (i = 0; i < 200; i++)
    {
        if (sTestConvoyItems[i] != 0 && !SimIsAllowedItem(sTestConvoyItems[i], simFlags))
            sTestConvoyItems[i] = 0;
    }
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & (US_DEAD | US_BIT16)))
            continue;
        for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
        {
            if (u->items[slot] != 0 && !SimIsAllowedItem(u->items[slot], simFlags))
                u->items[slot] = 0;
        }
        UnitRemoveInvalidItems(u);
    }
}

static int SimCountTotalUsesByKind(int kind)
{
    /* kind: 0 = weapons, 1 = staves, 2 = medicines, 3 = lockpicks */
    int i, slot, sum = 0;
    for (i = 0; i < 200; i++)
    {
        u16 it = sTestConvoyItems[i];
        u16 id = GetItemIndex(it);
        if (id == 0) continue;
        if (kind == 0 && (GetItemAttributes(it) & IA_WEAPON))
            sum += GetItemUses(it);
        else if (kind == 1 && (GetItemAttributes(it) & IA_STAFF))
            sum += GetItemUses(it);
        else if (kind == 2 && SimIsMedicineItemId(id))
            sum += GetItemUses(it);
        else if (kind == 3 && id == ITEM_LOCKPICK)
            sum += GetItemUses(it);
    }
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & (US_DEAD | US_BIT16)))
            continue;
        for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
        {
            u16 it = u->items[slot];
            u16 id = GetItemIndex(it);
            if (id == 0) continue;
            if (kind == 0 && (GetItemAttributes(it) & IA_WEAPON))
                sum += GetItemUses(it);
            else if (kind == 1 && (GetItemAttributes(it) & IA_STAFF))
                sum += GetItemUses(it);
            else if (kind == 2 && SimIsMedicineItemId(id))
                sum += GetItemUses(it);
            else if (kind == 3 && id == ITEM_LOCKPICK)
                sum += GetItemUses(it);
        }
    }
    return sum;
}

static int ShopContainsItem(const u16 * shopList, u16 itemId)
{
    int i;
    if (shopList == NULL) return 0;
    for (i = 0; shopList[i] != 0; i++)
        if (shopList[i] == itemId) return 1;
    return 0;
}

/* Buy directly from REAL gPlaySt.partyGoldAmount (pre-clear treasury ONLY!) into real convoy */
static int SimBuyFromShopToConvoy(const u16 * shopList, u16 itemId, struct NoGrindSimReport * out, int simFlags)
{
    u16 newItem;
    int cost;
    if (!ShopContainsItem(shopList, itemId))
        return 0;
    newItem = (u16)MakeNewItem(itemId);
    if (!SimIsAllowedItem(newItem, simFlags))
        return 0;
    cost = GetItemCost(newItem);
    if (cost <= 0 || gPlaySt.partyGoldAmount < (u32)cost)
    {
        if (cost > 0)
            out->shopPurchasesFailed++;
        return 0;
    }
    gPlaySt.partyGoldAmount -= (u32)cost;
    out->goldSpent += (u32)cost;
    return SimConvoyAddItem(newItem, simFlags);
}

static int SimEffectiveLevel(const struct Unit * u)
{
    if (u == NULL || u->pClassData == NULL) return 0;
    return u->level + ((u->pClassData->attributes & CA_PROMOTED) ? 20 : 0);
}

/* Move an item from sTestConvoyItems[convoyIdx] into u->items[], swapping an unused slot
 * back into convoy if u's 5-slot inventory is full. Returns the equipped slot index. */
static int SimMoveConvoyItemToUnit(struct Unit * u, int convoyIdx)
{
    int slot;
    u16 item = sTestConvoyItems[convoyIdx];
    EXPECT(item != 0);
    for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
    {
        if (u->items[slot] == 0)
        {
            u->items[slot] = item;
            sTestConvoyItems[convoyIdx] = 0;
            return slot;
        }
    }
    /* Full 5-slot inventory: swap slot 4 back to convoy */
    sTestConvoyItems[convoyIdx] = u->items[UNIT_ITEM_COUNT - 1];
    u->items[UNIT_ITEM_COUNT - 1] = item;
    return UNIT_ITEM_COUNT - 1;
}

/* Strict map-active deployment predicate (Finding 2 / 4945615013):
 * excludes dead, benched (US_NOT_DEPLOYED), and unavailable blue units. */
static int SimIsUnitActiveOnMap(const struct Unit * u)
{
    if (u == NULL || u->pCharacterData == NULL || u->pClassData == NULL)
        return 0;
    if ((u->state & (US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE)) != 0)
        return 0;
    if (u->curHP <= 0)
        return 0;
    return 1;
}

/* Stash spare items (slots 1..4) from non-core living blue allies into convoy.
 * During Prep Screen (includeBenchedInPrep == 1), bench units' spare items are legally
 * accessible via FE8 Prep Supply; during in-map turns (== 0), only deployed map units apply. */
static int SimStashNonCoreSpareItemsToConvoy(int simFlags, int includeBenchedInPrep)
{
    int i, slot, moved = 0;
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        u8 cid;
        if (u == NULL || u->pCharacterData == NULL || (u->state & (US_UNAVAILABLE & ~US_NOT_DEPLOYED)))
            continue;
        if (!includeBenchedInPrep && !SimIsUnitActiveOnMap(u))
            continue;
        cid = u->pCharacterData->number;
        /* Keep core combat/healer inventories in-hand; stash newly joined non-core spare gear in convoy
         * (leaving slot 0 so every unit still holds a personal weapon if ever needed). */
        if (cid == GRADO_CHAR_AMELIA || cid == GRADO_CHAR_DUESSEL
            || cid == GRADO_CHAR_CORMAG || cid == GRADO_CHAR_GERIK
            || cid == GRADO_CHAR_NATASHA || cid == GRADO_CHAR_ELNA
            || cid == GRADO_CHAR_SALEH || cid == GRADO_CHAR_TANA
            || cid == GRADO_CHAR_LARACHEL || cid == GRADO_CHAR_DOZLA)
            continue;
        {
            int keptReinLockpick = 0;
            for (slot = 1; slot < UNIT_ITEM_COUNT; slot++)
            {
                if (u->items[slot] != 0)
                {
                    /* Keep Rein's primary working Lockpick in-hand so durability decrements
                     * visibly across chapters; stash spare Lockpicks and other items in convoy. */
                    if (cid == GRADO_CHAR_REIN && !keptReinLockpick
                        && GetItemIndex(u->items[slot]) == ITEM_LOCKPICK)
                    {
                        keptReinLockpick = 1;
                        continue;
                    }
                    if (SimConvoyAddItem(u->items[slot], simFlags))
                    {
                        u->items[slot] = 0;
                        moved++;
                    }
                }
            }
        }
        UnitRemoveInvalidItems(u);
    }
    return moved;
}

static int SimCountUnitItemId(const struct Unit * u, u16 itemId)
{
    int slot, cnt = 0;
    if (u == NULL) return 0;
    for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
        if (GetItemIndex(u->items[slot]) == itemId && GetItemUses(u->items[slot]) > 0)
            cnt++;
    return cnt;
}

static int SimCountMandatoryChests(u8 ch)
{
    const EventListScr * ev = TestGetChapterLocationEvents(ch);
    int cnt = 0;
    if (ev == NULL)
        return 0;
    while ((ev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(ev[0] & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL || cmd == EVT_LIST_CMD_CHES)
        {
            u32 xy = (u32)ev[2];
            s8 cx = (s8)(xy & 0xFFu);
            s8 cy = (s8)((xy >> 8) & 0xFFu);
            u8 tcmd = (u8)((xy >> 16) & 0xFFu);
            if (tcmd == TILE_COMMAND_CHEST && !(ch == GRADO_CHAPTER_CH05 && cx == 8 && cy == 2))
                cnt++;
        }
        ev += 3;
    }
    return cnt;
}

/* Select a legal deployment-bounded squad of at most chapterDeployCap units from the
 * persistent blue roster, mark all non-deployed units US_NOT_DEPLOYED, and position
 * deployed units on the chapter's real sGradoCh*DeploySlots coordinates.
 * On chest chapters (except CH-15, where all 11 core units deploy and CH-15's Temple Vendor
 * supplies a purchased ITEM_CHESTKEY), prioritize a recruited Thief/Rogue within cap. */
static void SimSelectAndPositionDeployment(
    u8 ch, const struct ChapterEventGroup * grp, struct NoGrindSimReport * out)
{
    static const u8 kDeployPriority[26] = {
        GRADO_CHAR_AMELIA,   GRADO_CHAR_DUESSEL,  GRADO_CHAR_NATASHA, GRADO_CHAR_CORMAG,
        GRADO_CHAR_GERIK,    GRADO_CHAR_SALEH,    GRADO_CHAR_TANA,    GRADO_CHAR_LARACHEL,
        GRADO_CHAR_DOZLA,    GRADO_CHAR_VERA,     GRADO_CHAR_KNOLL,   GRADO_CHAR_ELNA,
        GRADO_CHAR_ARTUR,    GRADO_CHAR_REVA,     GRADO_CHAR_ODO,     GRADO_CHAR_PERRIN,
        GRADO_CHAR_REIN,     GRADO_CHAR_FALK,     GRADO_CHAR_HALRIC,  GRADO_CHAR_VANESSA,
        GRADO_CHAR_FRANZ,    GRADO_CHAR_NEIMI,    GRADO_CHAR_COLM,    GRADO_CHAR_MARISA,
        GRADO_CHAR_EWAN,     GRADO_CHAR_TETHYS,
    };
    const struct UnitDefinition * deploySlots;
    int chapterDeployCap = CountDeploySlots(grp);
    int livingBlue = 0;
    int selectedCount = 0;
    int preBattleDeployedCount = 0;
    int wantThiefDeploy = (SimCountMandatoryChests(ch) > 0 && ch != GRADO_CHAPTER_CH15) ? 1 : 0;
    int i, p;

    EXPECT(grp != NULL && grp->playerUnitsInNormal != NULL);
    deploySlots = (const struct UnitDefinition *)grp->playerUnitsInNormal;
    EXPECT(chapterDeployCap >= 3 && chapterDeployCap <= 12);

    /* Bench every living available blue unit first before choosing up to chapterDeployCap active units.
     * Note: FE8 US_UNAVAILABLE == (US_DEAD | US_NOT_DEPLOYED | US_BIT16), so roster eligibility
     * checks (US_UNAVAILABLE & ~US_NOT_DEPLOYED) == (US_DEAD | US_BIT16). */
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & (US_UNAVAILABLE & ~US_NOT_DEPLOYED)))
            continue;
        u->state |= US_NOT_DEPLOYED;
        livingBlue++;
    }

    /* Slot 0: force-deployed leader Amelia */
    {
        struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        if (am != NULL && UNIT_FACTION(am) == FACTION_BLUE
            && !(am->state & (US_UNAVAILABLE & ~US_NOT_DEPLOYED))
            && (am->state & US_NOT_DEPLOYED) && selectedCount < chapterDeployCap)
        {
            am->state &= ~US_NOT_DEPLOYED;
            am->xPos = deploySlots[selectedCount].xPosition;
            am->yPos = deploySlots[selectedCount].yPosition;
            selectedCount++;
        }
    }

    /* On chest chapters (CH-05/08/10/12/14/16/17), legally deploy an available Thief/Rogue
     * within the chapter's real deploy cap (CH-04 recruits Rein in-map; CH-15 uses Temple Vendor Chest Key). */
    if (wantThiefDeploy && selectedCount < chapterDeployCap)
    {
        static const u8 kThiefOrder[2] = { GRADO_CHAR_REIN, GRADO_CHAR_COLM };
        int t;
        for (t = 0; t < 2; t++)
        {
            struct Unit * th = GetUnitFromCharId(kThiefOrder[t]);
            if (th != NULL && th->pCharacterData != NULL && UNIT_FACTION(th) == FACTION_BLUE
                && !(th->state & (US_UNAVAILABLE & ~US_NOT_DEPLOYED))
                && (th->state & US_NOT_DEPLOYED)
                && ((UNIT_CATTRIBUTES(th) & CA_THIEF) || th->pClassData->number == CLASS_ROGUE))
            {
                th->state &= ~US_NOT_DEPLOYED;
                th->xPos = deploySlots[selectedCount].xPosition;
                th->yPos = deploySlots[selectedCount].yPosition;
                selectedCount++;
                break;
            }
        }
    }

    /* Deploy core fighters/healers strictly up to chapterDeployCap */
    for (p = 0; p < 26 && selectedCount < chapterDeployCap; p++)
    {
        struct Unit * u = GetUnitFromCharId(kDeployPriority[p]);
        if (u == NULL || u->pCharacterData == NULL || UNIT_FACTION(u) != FACTION_BLUE
            || (u->state & (US_UNAVAILABLE & ~US_NOT_DEPLOYED)))
            continue;
        if (!(u->state & US_NOT_DEPLOYED))
            continue;
        u->state &= ~US_NOT_DEPLOYED;
        u->xPos = deploySlots[selectedCount].xPosition;
        u->yPos = deploySlots[selectedCount].yPosition;
        selectedCount++;
    }

    /* Fill any remaining slots if additional living blue units exist outside the priority list */
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN && selectedCount < chapterDeployCap; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & (US_UNAVAILABLE & ~US_NOT_DEPLOYED)))
            continue;
        if (!(u->state & US_NOT_DEPLOYED))
            continue;
        u->state &= ~US_NOT_DEPLOYED;
        u->xPos = deploySlots[selectedCount].xPosition;
        u->yPos = deploySlots[selectedCount].yPosition;
        selectedCount++;
    }

    /* Independently recount active deployed blue units and enforce cap invariant */
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        if (SimIsUnitActiveOnMap(GetUnit(i)))
            preBattleDeployedCount++;
    }
    EXPECT(preBattleDeployedCount >= 1 && preBattleDeployedCount <= chapterDeployCap);
    if (livingBlue > chapterDeployCap)
        EXPECT(preBattleDeployedCount == chapterDeployCap);
    EXPECT(SimIsUnitActiveOnMap(GetUnitFromCharId(GRADO_CHAR_AMELIA)));

    out->deployCapChaptersEnforced++;
    if (ch == GRADO_CHAPTER_CH09)
        out->ch09PreBattleDeployed = preBattleDeployedCount;
}

/* Execute a non-chest GIVEITEMTO EventScr (village/area/ending reward) on Amelia's real
 * inventory without saving/restoring her existing slots; newly awarded items route to Supply. */
static void SimRunRewardEventScr(const EventScr * scr, int simFlags)
{
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    struct ExecTrace tr;
    int slotsBefore, slot;

    EXPECT(amelia != NULL && scr != NULL);
    slotsBefore = GetUnitItemCount(amelia);
    gActiveUnit = amelia;
    memset(&tr, 0, sizeof(tr));
    RunEventScr(scr, &tr);
    for (slot = slotsBefore; slot < UNIT_ITEM_COUNT; slot++)
    {
        if (amelia->items[slot] != 0)
        {
            SimConvoyAddItem(amelia->items[slot], simFlags);
            amelia->items[slot] = 0;
        }
    }
    UnitRemoveInvalidItems(amelia);
    SimStripAllBlueRestrictedItems(simFlags);
}

/* Locate an open shop in chapter `ch` selling `itemId`, verified through REAL production
 * ArmoryCommandUsability / VendorCommandUsability on deployed `buyer`. */
static const u16 * SimFindOpenChapterShopSellingItem(u8 ch, u16 itemId, struct Unit * buyer)
{
    const EventListScr * ev = TestGetChapterLocationEvents(ch);
    s8 savedX, savedY;
    struct Unit * savedActive;

    if (ev == NULL || !SimIsUnitActiveOnMap(buyer))
        return NULL;

    savedX = buyer->xPos;
    savedY = buyer->yPos;
    savedActive = gActiveUnit;

    while ((ev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(ev[0] & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_SHOP)
        {
            const u16 * list = (const u16 *)(uintptr_t)ev[1];
            u32 xy = (u32)ev[2];
            s8 sx = (s8)(xy & 0xFFu);
            s8 sy = (s8)((xy >> 8) & 0xFFu);
            u8 stype = (u8)((xy >> 16) & 0xFFu);
            if (ShopContainsItem(list, itemId))
            {
                u8 avail = MENU_NOTSHOWN;
                buyer->xPos = sx;
                buyer->yPos = sy;
                gActiveUnit = buyer;
                if (stype == TILE_COMMAND_ARMORY)
                    avail = ArmoryCommandUsability(NULL, 0);
                else if (stype == TILE_COMMAND_VENDOR)
                    avail = VendorCommandUsability(NULL, 0);
                if (avail == MENU_ENABLED)
                {
                    buyer->xPos = savedX;
                    buyer->yPos = savedY;
                    gActiveUnit = savedActive;
                    return list;
                }
            }
        }
        ev += 3;
    }

    buyer->xPos = savedX;
    buyer->yPos = savedY;
    gActiveUnit = savedActive;
    return NULL;
}

/* Select an eligible DEPLOYED opener for chest (cx, cy) using REAL production FE8 predicates:
 *   1. Deployed CLASS_ROGUE passing PickCommandUsability (free Pick)
 *   2. Deployed unit passing ChestCommandUsability (CA_THIEF + ITEM_LOCKPICK, or any unit +
 *      ITEM_CHESTKEY / ITEM_CHESTKEY_BUNDLE)
 *   3. Legal withdrawal of ITEM_LOCKPICK (for deployed CA_THIEF) or ITEM_CHESTKEY/_BUNDLE
 *      (for deployed unit) from Supply/Convoy, re-verified via ChestCommandUsability
 *   4. Legal purchase of ITEM_CHESTKEY from an open shop in this chapter (deducting real
 *      partyGoldAmount and recording goldSpent/chestKeyGoldSpent), re-verified via ChestCommandUsability. */
static int SimSelectDeployedChestOpener(
    u8 ch, s8 cx, s8 cy, int simFlags, struct NoGrindSimReport * out,
    struct Unit ** outOpener, int * outUseRoguePick)
{
    int i, ci;
    struct Unit * fallbackUnit = NULL;

    *outOpener = NULL;
    *outUseRoguePick = 0;

    if (cx < 0 || cx >= gBmMapSize.x || cy < 0 || cy >= gBmMapSize.y)
        return 0;
    if (gBmMapTerrain[cy][cx] != TERRAIN_CHEST_FULL || !IsThereClosedChestAt(cx, cy))
        return 0;

    /* Pass 1: Deployed CLASS_ROGUE passing real PickCommandUsability */
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        s8 ox, oy;
        u8 avail;
        if (!SimIsUnitActiveOnMap(u))
            continue;
        if (fallbackUnit == NULL)
            fallbackUnit = u;
        ox = u->xPos; oy = u->yPos;
        u->xPos = cx; u->yPos = cy;
        gActiveUnit = u;
        avail = PickCommandUsability(NULL, 0);
        u->xPos = ox; u->yPos = oy;
        if (avail == MENU_ENABLED)
        {
            *outOpener = u;
            *outUseRoguePick = 1;
            return 1;
        }
    }

    /* Pass 2: Deployed unit already carrying a usable Lockpick (if CA_THIEF) or Chest Key */
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        s8 ox, oy;
        u8 avail;
        if (!SimIsUnitActiveOnMap(u))
            continue;
        ox = u->xPos; oy = u->yPos;
        u->xPos = cx; u->yPos = cy;
        gActiveUnit = u;
        avail = ChestCommandUsability(NULL, 0);
        u->xPos = ox; u->yPos = oy;
        if (avail == MENU_ENABLED && GetUnitKeyItemSlotForTerrain(u, TERRAIN_CHEST_FULL) >= 0)
        {
            *outOpener = u;
            return 1;
        }
    }

    /* Pass 3: Deployed CA_THIEF withdraws ITEM_LOCKPICK from Supply/Convoy */
    for (ci = 0; ci < 200; ci++)
    {
        if (GetItemIndex(sTestConvoyItems[ci]) == ITEM_LOCKPICK && GetItemUses(sTestConvoyItems[ci]) > 0)
        {
            for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
            {
                struct Unit * u = GetUnit(i);
                s8 ox, oy;
                u8 avail;
                if (!SimIsUnitActiveOnMap(u) || !(UNIT_CATTRIBUTES(u) & CA_THIEF))
                    continue;
                SimMoveConvoyItemToUnit(u, ci);
                ox = u->xPos; oy = u->yPos;
                u->xPos = cx; u->yPos = cy;
                gActiveUnit = u;
                avail = ChestCommandUsability(NULL, 0);
                u->xPos = ox; u->yPos = oy;
                if (avail == MENU_ENABLED)
                {
                    *outOpener = u;
                    return 1;
                }
            }
            break;
        }
    }

    /* Pass 4: Deployed unit withdraws ITEM_CHESTKEY / ITEM_CHESTKEY_BUNDLE from Supply/Convoy */
    if (fallbackUnit != NULL)
    {
        for (ci = 0; ci < 200; ci++)
        {
            u16 id = GetItemIndex(sTestConvoyItems[ci]);
            if ((id == ITEM_CHESTKEY || id == ITEM_CHESTKEY_BUNDLE) && GetItemUses(sTestConvoyItems[ci]) > 0)
            {
                s8 ox = fallbackUnit->xPos, oy = fallbackUnit->yPos;
                u8 avail;
                SimMoveConvoyItemToUnit(fallbackUnit, ci);
                fallbackUnit->xPos = cx; fallbackUnit->yPos = cy;
                gActiveUnit = fallbackUnit;
                avail = ChestCommandUsability(NULL, 0);
                fallbackUnit->xPos = ox; fallbackUnit->yPos = oy;
                if (avail == MENU_ENABLED)
                {
                    *outOpener = fallbackUnit;
                    return 1;
                }
            }
        }
    }

    /* Pass 5: Legally purchase ITEM_CHESTKEY from an open chapter shop using pre-clear gold */
    if (fallbackUnit != NULL && !(simFlags & SIM_FLAG_STRIP_KEYS))
    {
        const u16 * shop = SimFindOpenChapterShopSellingItem(ch, ITEM_CHESTKEY, fallbackUnit);
        if (shop != NULL)
        {
            u32 spentBefore = out->goldSpent;
            if (SimBuyFromShopToConvoy(shop, ITEM_CHESTKEY, out, simFlags))
            {
                out->chestKeyGoldSpent += (out->goldSpent - spentBefore);
                for (ci = 0; ci < 200; ci++)
                {
                    if (GetItemIndex(sTestConvoyItems[ci]) == ITEM_CHESTKEY
                        && GetItemUses(sTestConvoyItems[ci]) > 0)
                    {
                        s8 ox = fallbackUnit->xPos, oy = fallbackUnit->yPos;
                        u8 avail;
                        SimMoveConvoyItemToUnit(fallbackUnit, ci);
                        fallbackUnit->xPos = cx; fallbackUnit->yPos = cy;
                        gActiveUnit = fallbackUnit;
                        avail = ChestCommandUsability(NULL, 0);
                        fallbackUnit->xPos = ox; fallbackUnit->yPos = oy;
                        EXPECT(avail == MENU_ENABLED);
                        *outOpener = fallbackUnit;
                        return 1;
                    }
                }
            }
        }
    }

    return 0;
}

/* Open a single chest strictly via a legal deployed opener, permanent durability consumption
 * via real UnitUpdateUsedItem (GetItemAfterUse + UnitRemoveInvalidItems), and real production
 * StartAvailableChestTileEvent(cx, cy) — with NO unregistered-chest EventScr fallback! */
static int SimTryOpenChestAt(u8 ch, s8 cx, s8 cy, int simFlags, struct NoGrindSimReport * out)
{
    struct Unit * opener = NULL;
    int useRoguePick = 0;
    struct ExecTrace tr;
    int slotsBefore, slot;
    int realDispatchesBefore, callCountBefore;
    u16 keyId = 0;

    if (!SimSelectDeployedChestOpener(ch, cx, cy, simFlags, out, &opener, &useRoguePick))
    {
        out->chestsBlockedNoOpener++;
        return 0;
    }

    EXPECT(SimIsUnitActiveOnMap(opener));
    opener->xPos = cx;
    opener->yPos = cy;
    gActiveUnit = opener;

    if (useRoguePick)
    {
        EXPECT(PickCommandUsability(NULL, 0) == MENU_ENABLED);
        out->roguePicksExecuted++;
    }
    else
    {
        int keySlot, usesBefore, countBefore;
        EXPECT(ChestCommandUsability(NULL, 0) == MENU_ENABLED);
        keySlot = GetUnitKeyItemSlotForTerrain(opener, TERRAIN_CHEST_FULL);
        EXPECT(keySlot >= 0);
        keyId = GetItemIndex(opener->items[keySlot]);
        usesBefore = GetItemUses(opener->items[keySlot]);
        countBefore = SimCountUnitItemId(opener, keyId);
        EXPECT(usesBefore > 0);

        /* Permanently consume 1 durability on opener's REAL inventory (never restored!). */
        UnitUpdateUsedItem(opener, keySlot);

        if (usesBefore == 1)
            EXPECT(SimCountUnitItemId(opener, keyId) == countBefore - 1);
        else
            EXPECT(GetItemIndex(opener->items[keySlot]) == keyId
                && GetItemUses(opener->items[keySlot]) == usesBefore - 1);

        if (keyId == ITEM_LOCKPICK)
            out->lockpickUsesConsumed++;
        else
            out->chestKeyUsesConsumed++;
    }

    /* Dispatch strictly through REAL production StartAvailableChestTileEvent(cx, cy).
     * Never falls back to directly executing an EventScr if chest registration is missing! */
    slotsBefore = GetUnitItemCount(opener);
    realDispatchesBefore = sRealScriptedChestDispatches;
    callCountBefore = sCallEventCount;
    memset(&tr, 0, sizeof(tr));
    sDispatchCallEvent = 1;
    sActiveExecTrace = &tr;
    StartAvailableChestTileEvent(cx, cy);
    sDispatchCallEvent = 0;
    sActiveExecTrace = NULL;

    /* If StartAvailableChestTileEvent did not dispatch a scripted chest EventScr (e.g., missing
     * Grado_TryDispatchScriptedChest registration fell through to vanilla CallChestOpeningEvent),
     * record the missing registration and do NOT count the chest as opened! */
    if (sCallEventCount == callCountBefore)
    {
        out->chestsUnregisteredFallback++;
        return 0;
    }

    /* Preserve CH-04's separate production route in native_flags.c (NOT grado_chest_dispatch.c). */
    if (ch == CHAPTER_L_4 && cx == 14 && cy == 3)
    {
        EXPECT(sRealScriptedChestDispatches == realDispatchesBefore);
        EXPECT(sCallEventCount > callCountBefore);
        EXPECT(sLastCalledEvent == (const u16 *)EventScr_GradoCh04_OpenChest);
        out->ch04SeparateRouteVerified = 1;
    }

    /* Route newly granted chest items from opener's added slot(s) to Supply without touching
     * opener's existing inventory or reverting the consumed Lockpick/Chest Key durability! */
    for (slot = slotsBefore; slot < UNIT_ITEM_COUNT; slot++)
    {
        u16 item = opener->items[slot];
        u16 id = GetItemIndex(item);
        if (id == 0)
            continue;
        if (!SimIsAllowedItem(item, simFlags))
        {
            opener->items[slot] = 0;
        }
        else
        {
            if (SimIsPromoItemId(id))
                out->chestPromoItemsAcquired++;
            /* Stash non-key chest loot (and CH-04's spare second Lockpick) in Supply */
            if (SimConvoyAddItem(item, simFlags))
                opener->items[slot] = 0;
        }
    }
    UnitRemoveInvalidItems(opener);

    /* If opener held 5 items and GIVEITEMTO overflowed directly into convoy, count & filter it */
    if (slotsBefore == UNIT_ITEM_COUNT && tr.itemsGivenCount > 0)
    {
        int g;
        for (g = 0; g < tr.itemsGivenCount; g++)
        {
            if (SimIsPromoItemId(tr.itemsGiven[g]))
                out->chestPromoItemsAcquired++;
        }
        for (slot = 0; slot < 200; slot++)
        {
            if (sTestConvoyItems[slot] != 0 && !SimIsAllowedItem(sTestConvoyItems[slot], simFlags))
                sTestConvoyItems[slot] = 0;
        }
    }

    out->chestsOpened++;
    return 1;
}

static void SimOpenChapterChests(u8 ch, int simFlags, struct NoGrindSimReport * out)
{
    const EventListScr * ev = TestGetChapterLocationEvents(ch);
    if (ev == NULL)
        return;
    while ((ev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(ev[0] & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL || cmd == EVT_LIST_CMD_CHES)
        {
            u32 xy = (u32)ev[2];
            s8 cx = (s8)(xy & 0xFFu);
            s8 cy = (s8)((xy >> 8) & 0xFFu);
            u8 tcmd = (u8)((xy >> 16) & 0xFFu);
            if (tcmd == TILE_COMMAND_CHEST)
            {
                /* On the mandatory-only path, skip optional CH-05 Lyon's Box chest (8,2)
                 * that unlocks optional gaiden CH-05X. */
                if (ch == GRADO_CHAPTER_CH05 && cx == 8 && cy == 2)
                {
                    ev += 3;
                    continue;
                }
                SimTryOpenChestAt(ch, cx, cy, simFlags, out);
            }
        }
        ev += 3;
    }
}

/* Promote eligible deployed persistent units using ONLY real acquired promotion items in convoy! */
static void SimTryPromoteFromConvoy(struct Unit * u, u16 preferredCrest)
{
    u8 targetClass;
    u16 chosenItem = 0;

    if (!SimIsUnitActiveOnMap(u))
        return;
    if ((u->pClassData->attributes & CA_PROMOTED) != 0)
        return;
    if (u->pClassData->number == CLASS_RECRUIT)
        return; /* Trainee Tier-0 -> Tier-1 handled at between-chapter Prep auto-promotion */
    if (u->level < 10)
        return;

    if (preferredCrest != 0 && SimConvoyCountItemId(preferredCrest) > 0
        && CanUnitUsePromotionItem(u, MakeNewItem(preferredCrest)) == TRUE)
    {
        chosenItem = preferredCrest;
    }
    else if (SimConvoyCountItemId(ITEM_MASTERSEAL) > 0
        && CanUnitUsePromotionItem(u, MakeNewItem(ITEM_MASTERSEAL)) == TRUE)
    {
        chosenItem = ITEM_MASTERSEAL;
    }
    if (chosenItem == 0)
        return;

    targetClass = gPromoJidLut[u->pClassData->number][0];
    EXPECT(targetClass != 0);
    EXPECT(SimConvoyConsumeItemId(chosenItem) == 1);
    ApplyUnitPromotion(u, targetClass);
}

/* Begin a new mandatory chapter while preserving ALL persistent FACTION_BLUE units,
 * convoy items, permanent flags, and partyGoldAmount! */
static void SimBeginChapter(u8 ch, int isFirstChapter, int simFlags)
{
    int i;
    if (isFirstChapter)
    {
        ResetWorld(ch, 0, 1);
        return;
    }
    /* Clear previous chapter's green NPCs and red enemies; keep persistent blue roster! */
    for (i = FACTION_GREEN + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u != NULL)
            ClearUnit(u);
    }
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(&gActionData, 0, sizeof(gActionData));
    memset(sTestBmMapUnitRows, 0, sizeof(sTestBmMapUnitRows));
    LoadChapterTerrain(ch);
    gPlaySt.chapterIndex = ch;
    LoadChapterTrapsFromEventGroup(ch);
    gPlaySt.chapterTurnNumber = 1;
    gActiveUnit = NULL;
    sMenuQueueLen = 0;
    sMenuQueuePos = 0;
    sDispatchCallEvent = 0;
    sActiveExecTrace = NULL;

    /* Standard FE8 between-chapter Prep: restore HP/status, clear moved bit,
     * and apply vanilla free Trainee Tier-0 Lv10 -> Tier-1 auto-promotion (Amelia Recruit -> Cavalier F). */
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & (US_DEAD | US_BIT16)))
            continue;
        if (u->pClassData->number == CLASS_RECRUIT && u->level >= 10)
        {
            u8 targetClass = gPromoJidLut[CLASS_RECRUIT][1]; /* CLASS_CAVALIER_F */
            EXPECT(targetClass == CLASS_CAVALIER_F);
            ApplyUnitPromotion(u, targetClass);
        }
        u->curHP = (s8)GetUnitMaxHp(u);
        u->state &= ~(US_UNSELECTABLE | US_HAS_MOVED | US_NOT_DEPLOYED);
        SetUnitStatus(u, UNIT_STATUS_NONE);
    }
    SimStripAllBlueRestrictedItems(simFlags);
}

/* Phase 1: Opening state, Prep supply, finite reinforcement waves, and legal chapter deployment! */
static void SimChapterPhase1_OpenAndSpawn(int chIdx, int simFlags, struct NoGrindSimReport * out)
{
    u8 ch = kChapters[chIdx].ch;
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(ch);
    u32 goldBefore = gPlaySt.partyGoldAmount;
    int t;

    kChapters[chIdx].initFn();

    /* FE8 Prep Screen: manage spare non-core gear into Supply, then select & position
     * a legal deployment-bounded squad of at most chapterDeployCap units! */
    SimStripAllBlueRestrictedItems(simFlags);
    SimStashNonCoreSpareItemsToConvoy(simFlags, 1);
    SimSelectAndPositionDeployment(ch, grp, out);

    switch (ch)
    {
        case CHAPTER_L_PROLOGUE:
            gPlaySt.chapterTurnNumber = 3; GradoCh00_SpawnReinforceWave1();
            gPlaySt.chapterTurnNumber = 4; GradoCh00_SpawnReinforceWave2();
            break;
        case CHAPTER_L_1:
            gPlaySt.chapterTurnNumber = 3; GradoCh01_SpawnReinforceWave1();
            gPlaySt.chapterTurnNumber = 4; GradoCh01_SpawnReinforceWave2();
            break;
        case CHAPTER_L_2:
            /* Turn 2 in-map Legitimacy choice + Roderich north withdrawal + Turn 3 wave + Turn 4 Armory unlock */
            GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_COUNCIL);
            GradoCh02_WithdrawRoderichAndGuards();
            GradoCh02_SpawnReinforceWave1();
            GradoCh02_TryOpenShopForTurn(4);
            break;
        case CHAPTER_L_3:
            for (t = 1; t <= 8; t++) GradoCh03_SpawnReinforceWave(t);
            break;
        case CHAPTER_L_4:
            for (t = 1; t <= 8; t++) GradoCh04_SpawnReinforceWave1(t);
            GradoCh04_SpawnReinforceWave2();
            break;
        case GRADO_CHAPTER_CH05:
            for (t = 1; t <= 8; t++) GradoCh05_SpawnReinforceWave(t);
            break;
        case GRADO_CHAPTER_CH06:
            for (t = 1; t <= 8; t++) GradoCh06_SpawnReinforceWave(t);
            break;
        case GRADO_CHAPTER_CH07:
            for (t = 1; t <= 8; t++) GradoCh07_SpawnReinforceWave(t);
            break;
        case GRADO_CHAPTER_CH08:
            for (t = 1; t <= 8; t++) GradoCh08_SpawnReinforceWave(t);
            break;
        case GRADO_CHAPTER_CH11:
            GradoCh11_PayPostPrepSubsidy();
            break;
        case GRADO_CHAPTER_CH12:
            for (t = 1; t <= 8; t++) GradoCh12_SummonPhantomWave(t);
            break;
        case GRADO_CHAPTER_CH13:
            for (t = 1; t <= 8; t++) GradoCh13_SpawnFiniteSurge(t);
            break;
        default:
            break;
    }

    SimStripAllBlueRestrictedItems(simFlags);
    if (simFlags & SIM_FLAG_STRIP_GOLD)
        gPlaySt.partyGoldAmount = 0;
    else if (gPlaySt.partyGoldAmount > goldBefore)
        out->goldEarned += (gPlaySt.partyGoldAmount - goldBefore);
}

/* Phase 2: In-map acquisitions (Talk recruits, villages, chests, in-map choices) & shopping
 * bounded strictly by PRE-CLEAR gPlaySt.partyGoldAmount! NEVER calls RecordClear / endingSceneEvents! */
static void SimChapterPhase2_InMapAcquireAndShop(u8 ch, int simFlags, struct NoGrindSimReport * out)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(ch);
    const EventListScr * ev;
    u32 goldBefore = gPlaySt.partyGoldAmount;
    u32 spentBefore = out->goldSpent;

    /* 2a. In-map Talk recruitments & villages/houses/in-map choices */
    switch (ch)
    {
        case CHAPTER_L_1:
            GradoCh01_VisitVillage1();
            GradoCh01_VisitVillage2();
            break;
        case CHAPTER_L_2:
            GradoCh02_RecruitOdo();
            GradoCh02_RecruitPerrin();
            GradoCh02_GrantCivicFunds();
            break;
        case CHAPTER_L_4:
            GradoCh04_RecruitRein();
            GradoCh04_VisitVillage();
            GradoCh04_VisitHouse();
            break;
        case GRADO_CHAPTER_CH05:
            GradoCh05_RecruitVera();
            GradoCh05_VisitSteward();
            /* Keep optional Lyon's Box (GRADO_FLAG_CH05X_OPEN) unopened on the mandatory-only path
             * so EventScr_GradoCh05_Ending follows its mandatory MNC2(GRADO_CHAPTER_CH06) branch. */
            break;
        case GRADO_CHAPTER_CH06:
            GradoCh06_VisitNorthVillage();
            break;
        case GRADO_CHAPTER_CH07:
            GradoCh07_TryRecruitFalk();
            break;
        case GRADO_CHAPTER_CH08:
            GradoCh08_RecruitHalric();
            GradoCh08_VisitVillage();
            GradoCh08_OpenChest(); /* Desert Customs Side-House (16,3) */
            break;
        case GRADO_CHAPTER_CH09:
            GradoCh09_RecruitElna();
            GradoCh09_RecruitArtur();
            GradoCh09_VisitVillage();
            GradoCh09_VisitReliefStation();
            break;
        case GRADO_CHAPTER_CH13:
            GradoCh13_VisitVillage();
            break;
        case GRADO_CHAPTER_CH14:
            GradoCh14_VisitVillage();
            break;
        case GRADO_CHAPTER_CH15:
            /* Mid-chapter escort negotiation DualChoice happens in-map before clear */
            GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_LIMITED);
            GradoCh15_ApplyRaustenDataChoice(GRADO_RAUSTEN_DATA_JOINT);
            break;
        default:
            break;
    }

    /* Enforce restricted-item / zero-gold controls on newly recruited Phase 2a allies
     * BEFORE Phase 2b attempts any chest opening or Chest Key shop purchase! */
    SimStripAllBlueRestrictedItems(simFlags);
    if (simFlags & SIM_FLAG_STRIP_GOLD)
        gPlaySt.partyGoldAmount = 0;

    /* 2b. Scripted in-map chests (TILE_COMMAND_CHEST via legal deployed opener +
     *     StartAvailableChestTileEvent) & CH-06 South Village (Mend) & CH-09 RetakeDepot (Restore).
     *     CH-02 East Vault (14,5) opens after Phase 3 combat defeats the CH-02 Thief who drops
     *     ITEM_CHESTKEY (since CH-02 Capital Armory is a pure physical-weapon Armory). */
    if (ch != CHAPTER_L_2)
        SimOpenChapterChests(ch, simFlags, out);

    ev = TestGetChapterLocationEvents(ch);
    if (ch == GRADO_CHAPTER_CH06 && ev != NULL)
    {
        while ((ev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
        {
            u16 cmd = (u16)(ev[0] & 0xFFFFu);
            if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL)
            {
                u32 xy = (u32)ev[2];
                u8 tcmd = (u8)((xy >> 16) & 0xFFu);
                if (tcmd == TILE_COMMAND_VISIT)
                {
                    const EventScr * scr = (const EventScr *)(uintptr_t)ev[1];
                    SimRunRewardEventScr(scr, simFlags);
                }
            }
            ev += 3;
        }
    }
    if (ch == GRADO_CHAPTER_CH09 && grp != NULL && grp->miscBasedEvents != NULL)
    {
        ev = grp->miscBasedEvents;
        while (ev[0] != 0)
        {
            u16 cmd = (u16)(ev[0] & 0xFFFFu);
            if (cmd == EVT_LIST_CMD_AREA)
            {
                const EventScr * scr = (const EventScr *)(uintptr_t)ev[1];
                SimRunRewardEventScr(scr, simFlags);
            }
            ev += 3;
        }
    }

    /* Strip restricted items first under negative controls, then stash spare gear from
     * active in-map units (e.g. newly recruited NPCs) ONLY — never touching benched units! */
    SimStripAllBlueRestrictedItems(simFlags);
    SimStashNonCoreSpareItemsToConvoy(simFlags, 0);

    if (simFlags & SIM_FLAG_STRIP_GOLD)
        gPlaySt.partyGoldAmount = 0;
    else
    {
        u32 spentDuringAcquire = out->goldSpent - spentBefore;
        if (gPlaySt.partyGoldAmount + spentDuringAcquire > goldBefore)
            out->goldEarned += (gPlaySt.partyGoldAmount + spentDuringAcquire - goldBefore);
    }

    /* Explicit CH-08 phase-separation invariant:
     * BEFORE Phase 3 combat & Phase 4 clear, Krahl MUST still be alive on the map,
     * and CH-08's post-clear Master Seal & +2,000G MUST NOT be available yet! */
    if (ch == GRADO_CHAPTER_CH08 && simFlags == 0)
    {
        struct Unit * krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);
        u16 ch08Clear = 0, taxPost = 0;
        EXPECT(krahl != NULL && (krahl->state & US_DEAD) == 0);
        EXPECT(SimConvoyCountItemId(ITEM_MASTERSEAL) == 0);
        GradoState_ReadSymbol(GRADO_FLAG_CH08_CLEAR, GRADO_CHAPTER_CH08, &ch08Clear);
        GradoState_ReadSymbol(GRADO_FLAG_CH08_TAXPOST, GRADO_CHAPTER_CH08, &taxPost);
        EXPECT(ch08Clear == 0 && taxPost == 0);
    }

    /* 2c. In-map shopping strictly from chapter's unlocked shop using ONLY pre-clear partyGoldAmount! */
    if (ch == CHAPTER_L_2 && GradoCh02_IsShopOpen())
    {
        const u16 * shop = FindShopListAt(grp, 1, 10, NULL);
        SimBuyFromShopToConvoy(shop, ITEM_LANCE_IRON, out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_SWORD_IRON, out, simFlags);
    }
    else if (ch == GRADO_CHAPTER_CH06)
    {
        const u16 * shop = FindShopListAt(grp, 2, 2, NULL);
        SimBuyFromShopToConvoy(shop, ITEM_STAFF_HEAL, out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_STAFF_HEAL, out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_VULNERARY,  out, simFlags);
    }
    else if (ch == GRADO_CHAPTER_CH08)
    {
        const u16 * shop = FindShopListAt(grp, 5, 13, NULL);
        SimBuyFromShopToConvoy(shop, ITEM_LANCE_STEEL, out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_SWORD_STEEL, out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_AXE_STEEL,   out, simFlags);
    }
    else if (ch == GRADO_CHAPTER_CH09 && GradoCh09_IsShopOpen())
    {
        const u16 * shop = FindShopListAt(grp, 19, 3, NULL);
        SimBuyFromShopToConvoy(shop, ITEM_STAFF_MEND, out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_STAFF_HEAL, out, simFlags);
    }
    else if (ch == GRADO_CHAPTER_CH14)
    {
        const u16 * shop = FindShopListAt(grp, 5, 15, NULL);
        SimBuyFromShopToConvoy(shop, ITEM_LANCE_SILVER, out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_SWORD_SILVER, out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_AXE_SILVER,   out, simFlags);
    }
    else if (ch == GRADO_CHAPTER_CH15 && GradoCh15_IsShopOpen())
    {
        const u16 * shop = FindShopListAt(grp, 4, 2, NULL);
        SimBuyFromShopToConvoy(shop, ITEM_STAFF_MEND,   out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_STAFF_PHYSIC, out, simFlags);
    }
    else if (ch == GRADO_CHAPTER_CH16)
    {
        const u16 * shop = FindShopListAt(grp, 22, 3, NULL);
        SimBuyFromShopToConvoy(shop, ITEM_LANCE_SILVER, out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_SWORD_SILVER, out, simFlags);
        SimBuyFromShopToConvoy(shop, ITEM_AXE_SILVER,   out, simFlags);
    }
}

/* Try to find or equip a preferred/any usable staff for deployed `healer`. Returns slot index or -1. */
static int SimEnsureUsableStaff(struct Unit * healer, u16 preferredId, int allowRestoreOnly)
{
    int slot, ci;
    if (!SimIsUnitActiveOnMap(healer))
        return -1;

    /* 1. Check preferred staff already in inventory */
    if (preferredId != 0)
    {
        for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
            if (GetItemIndex(healer->items[slot]) == preferredId
                && CanUnitUseStaff(healer, healer->items[slot]) == TRUE)
                return slot;
        for (ci = 0; ci < 200; ci++)
            if (GetItemIndex(sTestConvoyItems[ci]) == preferredId
                && CanUnitUseStaff(healer, sTestConvoyItems[ci]) == TRUE)
                return SimMoveConvoyItemToUnit(healer, ci);
    }
    if (allowRestoreOnly)
        return -1;

    /* 2. Any usable heal staff in inventory or convoy */
    for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
        if (SimIsHealStaffId(GetItemIndex(healer->items[slot]))
            && CanUnitUseStaff(healer, healer->items[slot]) == TRUE)
            return slot;
    for (ci = 0; ci < 200; ci++)
        if (SimIsHealStaffId(GetItemIndex(sTestConvoyItems[ci]))
            && CanUnitUseStaff(healer, sTestConvoyItems[ci]) == TRUE)
            return SimMoveConvoyItemToUnit(healer, ci);

    return -1;
}

/* Execute a real staff action (Heal/Mend/Physic for actual HP lost, or Restore for real status),
 * decrementing real durability via GetItemAfterUse and applying real GetBattleUnitStaffExp +
 * CheckBattleUnitLevelUp + UpdateUnitFromBattle! */
static int SimPerformRealStaffAction(
    struct Unit * target, u8 ch, int isRestore, int simFlags,
    int staffExpSpotChecked[4], struct NoGrindSimReport * out)
{
    static const u8 kHealerOrder[4] = {
        GRADO_CHAR_NATASHA, GRADO_CHAR_ELNA, GRADO_CHAR_LARACHEL, GRADO_CHAR_SALEH
    };
    u16 prefStaff = isRestore ? ITEM_STAFF_RESTORE
        : (ch >= GRADO_CHAPTER_CH15) ? ITEM_STAFF_PHYSIC
        : (ch >= GRADO_CHAPTER_CH09) ? ITEM_STAFF_MEND
        : ITEM_STAFF_HEAL;
    int h;

    if (simFlags & SIM_FLAG_STRIP_HEALING)
        return 0;
    if (!SimIsUnitActiveOnMap(target))
        return 0;
    if (!isRestore && target->curHP >= GetUnitMaxHp(target))
        return 0;
    if (isRestore && target->statusIndex == UNIT_STATUS_NONE)
        return 0;

    /* If Natasha is already promoted and Elna is deployed & unpromoted, let Elna train too */
    for (h = 0; h < 4; h++)
    {
        int idx = h;
        struct Unit * healer;
        struct Unit * nat = GetUnitFromCharId(GRADO_CHAR_NATASHA);
        struct Unit * eln = GetUnitFromCharId(GRADO_CHAR_ELNA);
        int staffSlot;
        struct BattleUnit hBu;
        u16 staffItem, staffId;
        int sExp;

        if (h == 0 && SimIsUnitActiveOnMap(nat) && (nat->pClassData->attributes & CA_PROMOTED)
            && SimIsUnitActiveOnMap(eln) && !(eln->pClassData->attributes & CA_PROMOTED))
            idx = 1;
        else if (h == 1 && SimIsUnitActiveOnMap(nat) && (nat->pClassData->attributes & CA_PROMOTED)
            && SimIsUnitActiveOnMap(eln) && !(eln->pClassData->attributes & CA_PROMOTED))
            idx = 0;

        healer = GetUnitFromCharId(kHealerOrder[idx]);
        if (!SimIsUnitActiveOnMap(healer) || healer == target)
            continue;

        staffSlot = SimEnsureUsableStaff(healer, prefStaff, isRestore);
        if (staffSlot < 0)
            continue;

        EXPECT(SimIsUnitActiveOnMap(healer) && SimIsUnitActiveOnMap(target));

        staffItem = healer->items[staffSlot];
        staffId = GetItemIndex(staffItem);
        EXPECT(CanUnitUseStaff(healer, staffItem) == TRUE);

        if (isRestore)
        {
            SetUnitStatus(target, UNIT_STATUS_NONE);
        }
        else
        {
            int hpBefore = target->curHP;
            int healAmt = GetUnitItemHealAmount(healer, staffItem);
            EXPECT(healAmt > 0);
            AddUnitHp(target, healAmt);
            EXPECT(target->curHP > hpBefore);
            out->hpHealedTotal += (target->curHP - hpBefore);
        }

        /* Real staff durability + real src/bmbattle.c::GetBattleUnitStaffExp + level-up + WEXP! */
        memset(&gBattleStats, 0, sizeof(gBattleStats));
        memset(gBattleHitArray, 0, sizeof(gBattleHitArray));
        InitBattleUnit(&hBu, healer);
        hBu.weaponSlotIndex = (u8)staffSlot;
        hBu.weapon = staffItem;
        hBu.weaponBefore = staffItem;
        hBu.weaponAttributes = GetItemAttributes(staffItem);
        hBu.weaponType = GetItemType(staffItem);
        hBu.canCounter = TRUE;
        hBu.wexpMultiplier = 1;

        sExp = GetBattleUnitStaffExp(&hBu);
        if (healer->exp != UNIT_EXP_DISABLED)
        {
            int promoted = ((healer->pClassData->attributes & CA_PROMOTED) != 0) ? 1 : 0;
            if (staffId == ITEM_STAFF_HEAL)    { EXPECT(sExp == (promoted ? 5  : 11)); staffExpSpotChecked[0] = 1; }
            if (staffId == ITEM_STAFF_MEND)    { EXPECT(sExp == (promoted ? 6  : 12)); staffExpSpotChecked[1] = 1; }
            if (staffId == ITEM_STAFF_PHYSIC)  { EXPECT(sExp == (promoted ? 11 : 22)); staffExpSpotChecked[2] = 1; }
            if (staffId == ITEM_STAFF_RESTORE) { EXPECT(sExp == (promoted ? 10 : 20)); staffExpSpotChecked[3] = 1; }
        }

        hBu.weapon = GetItemAfterUse(hBu.weapon);
        hBu.unit.items[staffSlot] = hBu.weapon;
        hBu.expGain = (s8)sExp;
        if (hBu.unit.exp != UNIT_EXP_DISABLED)
            hBu.unit.exp = (u8)(hBu.unit.exp + sExp);
        CheckBattleUnitLevelUp(&hBu);
        {
            int maxHpBefore = GetUnitMaxHp(healer);
            UpdateUnitFromBattle(healer, &hBu);
            if (GetUnitMaxHp(healer) > maxHpBefore)
                out->hpLevelUpGapTotal += (GetUnitMaxHp(healer) - maxHpBefore);
        }

        out->staffUsesConsumed++;
        out->healsExecuted++;
        out->staffExp += sExp;
        return 1;
    }

    return 0;
}

/* Fallback Vulnerary/Elixir self-heal when no staff is available and deployed unit took real HP damage */
static int SimUseMedicineForUnit(struct Unit * target, int simFlags, struct NoGrindSimReport * out)
{
    int slot, ci;
    if ((simFlags & SIM_FLAG_STRIP_HEALING) || !SimIsUnitActiveOnMap(target)
        || target->curHP >= GetUnitMaxHp(target))
        return 0;

    for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
    {
        u16 id = GetItemIndex(target->items[slot]);
        if (SimIsMedicineItemId(id))
        {
            int hpBefore = target->curHP;
            int healAmt = GetUnitItemHealAmount(target, target->items[slot]);
            AddUnitHp(target, healAmt);
            target->items[slot] = GetItemAfterUse(target->items[slot]);
            UnitRemoveInvalidItems(target);
            out->hpHealedTotal += (target->curHP - hpBefore);
            out->vulneraryUsesConsumed++;
            return 1;
        }
    }
    for (ci = 0; ci < 200; ci++)
    {
        u16 id = GetItemIndex(sTestConvoyItems[ci]);
        if (SimIsMedicineItemId(id))
        {
            int hpBefore = target->curHP;
            int healAmt = GetUnitItemHealAmount(target, sTestConvoyItems[ci]);
            AddUnitHp(target, healAmt);
            sTestConvoyItems[ci] = GetItemAfterUse(sTestConvoyItems[ci]);
            out->hpHealedTotal += (target->curHP - hpBefore);
            out->vulneraryUsesConsumed++;
            return 1;
        }
    }
    return 0;
}

/* Heal any injured DEPLOYED blue fighter using real staves (or medicines if staves are out). */
static void SimHealInjuredParty(u8 ch, int simFlags, int staffExpSpotChecked[4], struct NoGrindSimReport * out)
{
    int i;
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!SimIsUnitActiveOnMap(u))
            continue;
        while (u->curHP < GetUnitMaxHp(u))
        {
            if (SimPerformRealStaffAction(u, ch, 0, simFlags, staffExpSpotChecked, out))
                continue;
            if (SimUseMedicineForUnit(u, simFlags, out))
                continue;
            break;
        }
    }
}

struct SimAttackChoice
{
    struct Unit * fighter;
    int invSlot;       /* >= 0 if already in fighter->items[], -1 if from convoy */
    int convoyIdx;     /* >= 0 if from sTestConvoyItems[] */
    int range;
    int actorDmg;
    int actorHits;
    int incomingDmg;
    int hitRate;
    int killsFoe;
    int score;
};

/* Evaluate a candidate (fighter, weapon) pair via REAL src/bmbattle.c on REAL decoded map terrain */
static int SimEvalCandidateAttack(
    struct Unit * u, u16 item, int invSlot, int convoyIdx,
    struct Unit * foe, u8 ch,
    int * anyCouldDamage, int * anyCouldSurvive,
    struct SimAttackChoice * best)
{
    struct Unit tmp = *u;
    struct BattleUnit aBu, tBu;
    int slot, range, actorDmg, foeDmg, actorFollow, foeFollow, incomingDmg, totalActorDmg, killsFoe;
    int foeDrain, critRiskDmg;
    int isCoreGrower, isVetCarry, effLv, score;
    u8 cid = u->pCharacterData->number;

    if (!SimIsUnitActiveOnMap(u))
        return 0;
    if (CanUnitUseWeapon(&tmp, item) != TRUE)
        return 0;

    if (invSlot >= 0)
    {
        slot = invSlot;
    }
    else
    {
        slot = 0;
        tmp.items[0] = item;
    }

    range = PickWeaponAttackRange(item);
    PlaceAttackerAtRange(&tmp, foe, range);
    ComputeProductionBattleStats(&tmp, slot, foe, range, &aBu, &tBu);

    actorDmg = (aBu.battleAttack > tBu.battleDefense) ? (aBu.battleAttack - tBu.battleDefense) : 0;
    if (actorDmg <= 0 || aBu.battleEffectiveHitRate <= 0)
        return 0;
    *anyCouldDamage = 1;

    actorFollow = (aBu.battleSpeed >= tBu.battleSpeed + BATTLE_FOLLOWUP_SPEED_THRESHOLD) ? 1 : 0;
    foeFollow   = (tBu.battleSpeed >= aBu.battleSpeed + BATTLE_FOLLOWUP_SPEED_THRESHOLD) ? 1 : 0;
    foeDmg = (tBu.canCounter && tBu.weapon != 0 && tBu.battleEffectiveHitRate > 0
              && tBu.battleAttack > aBu.battleDefense)
        ? (tBu.battleAttack - aBu.battleDefense) : 0;

    /* Exact BattleUnwind order forecast: strike 1 -> counter (if foe alive) -> follow-up.
     * A reliable 1-strike finisher (2RN Hit >= 80%, i.e. >= 92.2% true hit) expects no counter;
     * if real BattleRoll2RN misses, real BattleGenerateReal still resolves the enemy counter! */
    if (foe->curHP <= actorDmg && aBu.battleEffectiveHitRate >= 80)
    {
        incomingDmg = 0;
        killsFoe = 1;
    }
    else
    {
        incomingDmg = foeDmg;
        if (actorFollow && foe->curHP <= actorDmg * 2)
            killsFoe = 1;
        else
        {
            killsFoe = 0;
            if (!actorFollow && foeFollow)
                incomingDmg += foeDmg;
        }
    }
    totalActorDmg = actorDmg * (1 + actorFollow);
    foeDrain = (tBu.canCounter && tBu.weapon != 0
        && GetItemWeaponEffect(tBu.weapon) == WPN_EFFECT_HPDRAIN && !killsFoe)
        ? incomingDmg : 0;
    critRiskDmg = (tBu.battleEffectiveCritRate > 0 && foeDmg > 0)
        ? (foeDmg * 3 + ((!actorFollow && foeFollow) ? foeDmg : 0))
        : incomingDmg;

    if (u->curHP <= incomingDmg)
        return 0;
    *anyCouldSurvive = 1;

    /* Realistic FE EXP routing: train growing core (Amelia, Cormag, Gerik) safely,
     * falling back to veteran Duessel / Saleh / Tana / Dozla when needed! */
    isCoreGrower = (cid == GRADO_CHAR_AMELIA || cid == GRADO_CHAR_CORMAG || cid == GRADO_CHAR_GERIK) ? 1 : 0;
    isVetCarry   = (cid == GRADO_CHAR_DUESSEL || cid == GRADO_CHAR_SALEH
                 || cid == GRADO_CHAR_TANA || cid == GRADO_CHAR_DOZLA) ? 1 : 0;
    effLv = SimEffectiveLevel(u);

    score = 0;
    if (isCoreGrower && u->exp != UNIT_EXP_DISABLED
        && !((u->pClassData->attributes & CA_PROMOTED) && u->level >= 10))
    {
        score += 10000;
        /* Keep Amelia/Cormag/Gerik advancing evenly until each carry reaches
         * promoted Lv10+, then share late-game EXP with peers so multiple carries mature. */
        score += (60 - effLv) * 120;
        if (ch >= GRADO_CHAPTER_CH11 && (cid == GRADO_CHAR_AMELIA || cid == GRADO_CHAR_GERIK))
            score += 2000;
        if (killsFoe)
            score += 600;
    }
    else if ((isVetCarry || isCoreGrower)
        && !((u->pClassData->attributes & CA_PROMOTED) && u->level >= 10))
    {
        score += 4000;
        if (cid == GRADO_CHAR_DUESSEL) score += 200;
        if (killsFoe) score += 100;
    }
    else if (isVetCarry || isCoreGrower)
    {
        score += 2000;
    }
    else
    {
        score += 1000;
    }

    /* Strongly prefer positive net damage against HP-drain (Nosferatu) enemies and crit-safe HP! */
    if (totalActorDmg > foeDrain)
        score += 3000 + (totalActorDmg - foeDrain) * 10;
    else
        score -= 8000;
    if (u->curHP > critRiskDmg)
        score += 12000;

    /* Prefer higher hit reliability and Silver/higher-Mt weapons on late bosses */
    score += aBu.battleEffectiveHitRate * 3;
    score += totalActorDmg * 4;
    /* Keep fighters comfortable on HP margin */
    score += (u->curHP - incomingDmg) * 2;
    /* Slight preference for already-carried weapon to avoid unnecessary convoy swaps */
    if (invSlot >= 0) score += 15;

    if (best->fighter == NULL || score > best->score)
    {
        best->fighter     = u;
        best->invSlot     = invSlot;
        best->convoyIdx   = convoyIdx;
        best->range       = range;
        best->actorDmg    = actorDmg;
        best->actorHits   = 1 + actorFollow;
        best->incomingDmg = incomingDmg;
        best->hitRate     = aBu.battleEffectiveHitRate;
        best->killsFoe    = killsFoe;
        best->score       = score;
    }
    return 1;
}

static void SimPromoteEligibleParty(u8 ch)
{
    struct Unit * amelia  = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    struct Unit * cormag  = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    struct Unit * gerik   = GetUnitFromCharId(GRADO_CHAR_GERIK);
    struct Unit * natasha = GetUnitFromCharId(GRADO_CHAR_NATASHA);

    if (ch < GRADO_CHAPTER_CH08)
        return;
    SimTryPromoteFromConvoy(cormag,  ITEM_ELYSIANWHIP);
    SimTryPromoteFromConvoy(gerik,   ITEM_HEROCREST);
    SimTryPromoteFromConvoy(amelia,  ITEM_KNIGHTCREST);
    SimTryPromoteFromConvoy(natasha, ITEM_GUIDINGRING);
}

/* Phase 3: Real production combat & real HP-loss-driven healing against EVERY alive red enemy! */
static int SimChapterPhase3_CombatAndHealing(
    u8 ch, int simFlags, int staffExpSpotChecked[4], struct NoGrindSimReport * out)
{
    int j, injectedUnkillable = 0;

    SimPromoteEligibleParty(ch);

    for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
    {
        struct Unit * foe = GetUnit(j);
        int isBoss, rounds = 0;

        if (foe == NULL || foe->pCharacterData == NULL || (foe->state & US_DEAD) || foe->curHP <= 0)
            continue;

        /* Unkillable-enemy negative control: harden the first encountered enemy to def=99, res=99 */
        if ((simFlags & SIM_FLAG_UNKILLABLE_ENEMY) && !injectedUnkillable)
        {
            foe->def = 99;
            foe->res = 99;
            injectedUnkillable = 1;
        }

        if (ch == GRADO_CHAPTER_CH08 && foe->pCharacterData->number == GRADO_CHAR_KRAHL)
            out->ch08KrahlFoughtBeforeClear = 1;

        isBoss = ((foe->pCharacterData->attributes & CA_BOSS) != 0) ? 1 : 0;

        /* CH-10 Weiss real Sleep-staff encounter -> cured via real ITEM_STAFF_RESTORE! */
        if (ch == GRADO_CHAPTER_CH10 && foe->pCharacterData->number == GRADO_CHAR_WEISS)
        {
            int sl = GetUnitItemSlot(foe, ITEM_STAFF_SLEEP);
            struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            if (sl >= 0 && SimIsUnitActiveOnMap(am)
                && CanUnitUseStaff(foe, foe->items[sl]) == TRUE)
            {
                SetUnitStatus(am, UNIT_STATUS_SLEEP);
                foe->items[sl] = GetItemAfterUse(foe->items[sl]);
                UnitRemoveInvalidItems(foe);
                SimPerformRealStaffAction(am, ch, 1, simFlags, staffExpSpotChecked, out);
            }
        }

        while (foe->curHP > 0)
        {
            struct SimAttackChoice best;
            int anyHadUsableWeapon = 0, anyCouldDamage = 0, anyCouldSurvive = 0;
            int i, slot, ci;
            int equipSlot;

            rounds++;
            if (rounds > 40)
            {
                out->ok = 0;
                out->failReason = "enemy_unkillable";
                return 0;
            }

            /* Heal any injured DEPLOYED fighters strictly from ACTUAL HP lost in prior rounds! */
            SimHealInjuredParty(ch, simFlags, staffExpSpotChecked, out);

            memset(&best, 0, sizeof(best));
            best.invSlot = -1;
            best.convoyIdx = -1;

            for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
            {
                struct Unit * u = GetUnit(i);
                if (!SimIsUnitActiveOnMap(u))
                    continue;
                if (u->statusIndex == UNIT_STATUS_SLEEP || u->statusIndex == UNIT_STATUS_PETRIFY)
                    continue;

                /* Check fighter's own 5-slot inventory */
                for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
                {
                    u16 it = u->items[slot];
                    if (it == 0 || !SimIsAllowedItem(it, simFlags))
                        continue;
                    if (CanUnitUseWeapon(u, it) == TRUE)
                    {
                        anyHadUsableWeapon = 1;
                        SimEvalCandidateAttack(u, it, slot, -1, foe, ch, &anyCouldDamage, &anyCouldSurvive, &best);
                    }
                }
                /* Check real convoy weapons usable by this fighter */
                for (ci = 0; ci < 200; ci++)
                {
                    u16 it = sTestConvoyItems[ci];
                    if (it == 0 || !SimIsAllowedItem(it, simFlags))
                        continue;
                    if (CanUnitUseWeapon(u, it) == TRUE)
                    {
                        anyHadUsableWeapon = 1;
                        SimEvalCandidateAttack(u, it, -1, ci, foe, ch, &anyCouldDamage, &anyCouldSurvive, &best);
                    }
                }
            }

            if (best.fighter == NULL)
            {
                out->ok = 0;
                if (!anyHadUsableWeapon)
                    out->failReason = "weapon_supply_exhausted";
                else if (!anyCouldDamage)
                    out->failReason = "enemy_unkillable";
                else
                    out->failReason = "healing_supply_exhausted";
                return 0;
            }

            EXPECT(SimIsUnitActiveOnMap(best.fighter));

            /* Equip weapon from convoy into real 5-slot inventory if needed, then move to slot 0 */
            if (best.invSlot >= 0)
                equipSlot = best.invSlot;
            else
                equipSlot = SimMoveConvoyItemToUnit(best.fighter, best.convoyIdx);

            EquipUnitItemSlot(best.fighter, equipSlot);
            EXPECT(CanUnitUseWeapon(best.fighter, best.fighter->items[0]) == TRUE);
            PlaceAttackerAtRange(best.fighter, foe, best.range);

            /* Resolve combat strictly through REAL linked src/bmbattle.c + src/rng.c:
             * BattleGenerateReal -> BattleGenerateRealInternal -> BattleUnwind (real
             * BattleRoll2RN / BattleRoll1RN, real misses, crits, follow-ups, real
             * BattleGenerateHitEffects incl. ITEM_DARK_NOSFERATU BATTLE_HIT_ATTR_HPSTEAL,
             * real GetItemAfterUse durability) -> BattleApplyExpGains -> UpdateUnitFromBattle! */
            {
                int actorUsesBefore, actorUsesAfter;
                struct BattleHit * hit;

                gActionData.scriptedBattleHits = 0;
                BattleGenerateReal(best.fighter, foe);

                actorUsesBefore = GetItemUses(gBattleActor.weaponBefore);
                actorUsesAfter  = GetItemUses(gBattleActor.weapon);
                if (actorUsesBefore > actorUsesAfter)
                    out->weaponUsesConsumed += (actorUsesBefore - actorUsesAfter);

                for (hit = gBattleHitArray; !(hit->info & BATTLE_HIT_INFO_END); hit++)
                {
                    if (hit->attributes & BATTLE_HIT_ATTR_MISS)
                        out->missesObserved++;
                    if (hit->attributes & BATTLE_HIT_ATTR_HPSTEAL)
                        out->hpDrainHitsObserved++;
                    if ((hit->info & BATTLE_HIT_INFO_RETALIATION) && !(hit->attributes & BATTLE_HIT_ATTR_MISS))
                        out->hpLostTotal += hit->hpChange;
                }

                if (gBattleActor.canCounter)
                    gBattleActor.unit.items[gBattleActor.weaponSlotIndex] = gBattleActor.weapon;
                if (gBattleTarget.canCounter)
                    gBattleTarget.unit.items[gBattleTarget.weaponSlotIndex] = gBattleTarget.weapon;

                {
                    int maxHpBefore = GetUnitMaxHp(best.fighter);
                    UpdateUnitFromBattle(best.fighter, &gBattleActor);
                    if (GetUnitMaxHp(best.fighter) > maxHpBefore)
                        out->hpLevelUpGapTotal += (GetUnitMaxHp(best.fighter) - maxHpBefore);
                }
                UpdateUnitFromBattle(foe, &gBattleTarget);

                out->combatExp += gBattleActor.expGain;

                if (best.fighter->curHP <= 0)
                {
                    out->ok = 0;
                    out->failReason = "healing_supply_exhausted";
                    return 0;
                }
                SimPromoteEligibleParty(ch);
            }
        }

        /* Enemy defeated! Mark dead & collect real enemy item drop into convoy */
        foe->state |= US_DEAD;
        out->enemiesDefeated++;
        if (isBoss)
            out->bossesDefeated++;
        if ((foe->state & US_DROP_ITEM) != 0)
        {
            u16 dropItem = (u16)GetUnitLastItem(foe);
            if (dropItem != 0)
                SimConvoyAddItem(dropItem, simFlags);
        }
        SimPromoteEligibleParty(ch);
    }

    return 1;
}

/* Phase 4: Post-clear rewards, ending choices, and boss withdrawal cleanup ONLY AFTER combat finishes! */
static void SimChapterPhase4_PostClearAndCleanup(u8 ch, int simFlags, struct NoGrindSimReport * out)
{
    u32 goldBefore = gPlaySt.partyGoldAmount;

    switch (ch)
    {
        case CHAPTER_L_PROLOGUE:
            GradoCh00_RecordClear();
            break;
        case CHAPTER_L_1:
            GradoCh01_RecordClear();
            break;
        case CHAPTER_L_2:
            GradoCh02_RecordClear();
            break;
        case CHAPTER_L_3:
            GradoCh03_RecordClear();
            break;
        case CHAPTER_L_4:
            GradoCh04_RecordClear();
            break;
        case GRADO_CHAPTER_CH05:
            GradoCh05_RecordClear();
            break;
        case GRADO_CHAPTER_CH06:
            GradoCh06_ApplyRenaisChoice(GRADO_RENAIS_LIMITED);
            GradoCh06_RecordClear();
            break;
        case GRADO_CHAPTER_CH07:
            GradoCh07_RecordClear();
            break;
        case GRADO_CHAPTER_CH08:
        {
            int saltMenu[2] = { 1, 0 }; /* CONCEDE + Confirm YES */
            int sealsBefore = SimConvoyCountItemId(ITEM_MASTERSEAL);
            QueueMenus(saltMenu, 2);
            SimRunRewardEventScr(gGradoCh08Events.endingSceneEvents, simFlags);
            if (simFlags == 0)
            {
                EXPECT(gPlaySt.partyGoldAmount == goldBefore + 2000u);
                EXPECT(SimConvoyCountItemId(ITEM_MASTERSEAL) == sealsBefore + 1);
                out->ch08PostClearRewardsDeferred = 1;
            }
            break;
        }
        case GRADO_CHAPTER_CH09:
            GradoCh09_RecordClear();
            break;
        case GRADO_CHAPTER_CH10:
            GradoCh10_ApplyTruthChoice(GRADO_TRUTH_LIMITED);
            GradoCh10_RecordClear();
            break;
        case GRADO_CHAPTER_CH11:
            GradoCh11_ApplyRationChoice(GRADO_RATION_EVEN);
            GradoCh11_RecordClear();
            break;
        case GRADO_CHAPTER_CH12:
            GradoCh12_RecordClear();
            break;
        case GRADO_CHAPTER_CH13:
            GradoCh13_ApplyWyvernChoice(GRADO_WYVERN_ARMY);
            GradoCh13_RecordClear();
            break;
        case GRADO_CHAPTER_CH14:
            GradoCh14_ApplyVillageChoice(GRADO_VILLAGE_MEDIATE);
            GradoCh14_RecordClear();
            break;
        case GRADO_CHAPTER_CH15:
            if (GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY) != NULL)
            {
                GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY)->xPos = 21;
                GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY)->yPos = 7;
            }
            GradoCh15_RecordClear();
            break;
        case GRADO_CHAPTER_CH16:
            GradoCh16_RecordClear();
            break;
        case GRADO_CHAPTER_CH17:
            GradoCh17_RecordClear();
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

    SimStripAllBlueRestrictedItems(simFlags);
    if (simFlags & SIM_FLAG_STRIP_GOLD)
        gPlaySt.partyGoldAmount = 0;
    else if (gPlaySt.partyGoldAmount > goldBefore)
        out->goldEarned += (gPlaySt.partyGoldAmount - goldBefore);
}

static void SimulateMandatoryNoGrindPath(int simFlags, struct NoGrindSimReport * out)
{
    int staffExpSpotChecked[4] = { 0, 0, 0, 0 }; /* Heal=11, Mend=12, Physic=22, Restore=20 */
    const char * firstMissedAnchor = NULL;
    u8 curCh = CHAPTER_L_PROLOGUE;
    u8 visitedMask[22];
    int visitedCount = 0;
    int firstMandatory = 1;

    memset(out, 0, sizeof(*out));
    memset(visitedMask, 0, sizeof(visitedMask));

    /* Use REAL linked src/rng.c with the same canonical deterministic seed (0x2468) as
     * RunTestLegalTurnClearability for authentic 2RN/1RN combat & growths across CH-00..CH-FINAL. */
    sUseControlledRn = 0;
    InitRN(0x2468);

    while (visitedCount < 22)
    {
        int i = FindChapterIndex(curCh);
        const struct ChapterEventGroup * grp;
        struct EndingTransitionScan trScan;
        struct Unit * amelia;
        struct Unit * duessel;
        struct Unit * natasha;
        struct Unit * cormag;
        struct Unit * gerik;
        u8 ch;

        EXPECT(i >= 0 && !kChapters[i].isOptional);
        EXPECT(!visitedMask[i]);
        visitedMask[i] = 1;
        visitedCount++;

        ch = kChapters[i].ch;
        grp = GetChapterEventDataPointer(ch);
        EXPECT(grp != NULL);

        SimBeginChapter(ch, firstMandatory, simFlags);
        firstMandatory = 0;

        /* Phase 1: Opening state, Prep supply, finite reinforcement waves, & legal chapter deployment */
        SimChapterPhase1_OpenAndSpawn(i, simFlags, out);

        amelia  = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        natasha = GetUnitFromCharId(GRADO_CHAR_NATASHA);

        /* Anchor A (CH-00 pre-combat band): Recruit Lv1, Veteran GK Lv8, Cleric Lv1 */
        if (ch == CHAPTER_L_PROLOGUE)
        {
            if (amelia != NULL && duessel != NULL && natasha != NULL
                && amelia->level >= 1 && duessel->level >= 8 && natasha->level >= 1)
                out->anchorsReached++;
            else if (firstMissedAnchor == NULL)
                firstMissedAnchor = "anchor_a_unattainable";
        }

        /* Phase 2: In-map acquisitions & shopping using ONLY pre-clear partyGoldAmount */
        SimChapterPhase2_InMapAcquireAndShop(ch, simFlags, out);

        /* Phase 3: Real linked src/bmbattle.c + src/rng.c combat & real HP-loss-driven healing */
        if (!SimChapterPhase3_CombatAndHealing(ch, simFlags, staffExpSpotChecked, out))
        {
            sUseControlledRn = 1;
            return;
        }

        /* CH-02 East Vault (14,5) is opened using the ITEM_CHESTKEY dropped by the defeated CH-02 Thief. */
        if (ch == CHAPTER_L_2)
            SimOpenChapterChests(ch, simFlags, out);

        /* Phase 4: Post-clear rewards, ending choices, and boss withdrawal cleanup */
        SimChapterPhase4_PostClearAndCleanup(ch, simFlags, out);

        amelia  = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        natasha = GetUnitFromCharId(GRADO_CHAR_NATASHA);
        cormag  = GetUnitFromCharId(GRADO_CHAR_CORMAG);
        gerik   = GetUnitFromCharId(GRADO_CHAR_GERIK);

        /* Check Anchor B..H level bands against ACTUAL simulated persistent party units! */
        if (ch == CHAPTER_L_3)
        {
            if (SimEffectiveLevel(amelia) >= 4 && SimEffectiveLevel(cormag) >= 9 && SimEffectiveLevel(natasha) >= 3)
                out->anchorsReached++;
            else if (firstMissedAnchor == NULL)
                firstMissedAnchor = "anchor_b_unattainable";
        }
        else if (ch == GRADO_CHAPTER_CH05)
        {
            if (SimEffectiveLevel(amelia) >= 6 && SimEffectiveLevel(cormag) >= 10 && SimEffectiveLevel(natasha) >= 4)
                out->anchorsReached++;
            else if (firstMissedAnchor == NULL)
                firstMissedAnchor = "anchor_c_unattainable";
        }
        else if (ch == GRADO_CHAPTER_CH08)
        {
            if (SimEffectiveLevel(amelia) >= 9 && SimEffectiveLevel(cormag) >= 12 && SimEffectiveLevel(gerik) >= 10)
                out->anchorsReached++;
            else if (firstMissedAnchor == NULL)
                firstMissedAnchor = "anchor_d_unattainable";
        }
        else if (ch == GRADO_CHAPTER_CH11)
        {
            int promotedCount = ((duessel && (duessel->pClassData->attributes & CA_PROMOTED)) ? 1 : 0)
                + ((cormag && (cormag->pClassData->attributes & CA_PROMOTED)) ? 1 : 0)
                + ((gerik && (gerik->pClassData->attributes & CA_PROMOTED)) ? 1 : 0)
                + ((amelia && (amelia->pClassData->attributes & CA_PROMOTED)) ? 1 : 0)
                + ((natasha && (natasha->pClassData->attributes & CA_PROMOTED)) ? 1 : 0);
            if (SimEffectiveLevel(cormag) >= 12 && SimEffectiveLevel(gerik) >= 12 && promotedCount >= 2)
                out->anchorsReached++;
            else if (firstMissedAnchor == NULL)
                firstMissedAnchor = "anchor_e_unattainable";
        }
        else if (ch == GRADO_CHAPTER_CH14)
        {
            int promo2 = 0;
            if (duessel && (duessel->pClassData->attributes & CA_PROMOTED) && duessel->level >= 2) promo2++;
            if (cormag  && (cormag->pClassData->attributes & CA_PROMOTED)  && cormag->level  >= 2) promo2++;
            if (gerik   && (gerik->pClassData->attributes & CA_PROMOTED)   && gerik->level   >= 2) promo2++;
            if (amelia  && (amelia->pClassData->attributes & CA_PROMOTED)  && amelia->level  >= 2) promo2++;
            if (promo2 >= 2)
                out->anchorsReached++;
            else if (firstMissedAnchor == NULL)
                firstMissedAnchor = "anchor_f_unattainable";
        }
        else if (ch == GRADO_CHAPTER_CH16)
        {
            int promoHigh = 0;
            if (duessel && (duessel->pClassData->attributes & CA_PROMOTED) && duessel->level >= 4) promoHigh++;
            if (cormag  && (cormag->pClassData->attributes & CA_PROMOTED)  && cormag->level  >= 4) promoHigh++;
            if (gerik   && (gerik->pClassData->attributes & CA_PROMOTED)   && gerik->level   >= 4) promoHigh++;
            if (amelia  && (amelia->pClassData->attributes & CA_PROMOTED)  && amelia->level  >= 4) promoHigh++;
            if (promoHigh >= 2)
                out->anchorsReached++;
            else if (firstMissedAnchor == NULL)
                firstMissedAnchor = "anchor_g_unattainable";
        }
        else if (ch == GRADO_CHAPTER_CHFINAL)
        {
            int promoEnd = 0;
            int wpnRem = SimCountTotalUsesByKind(0);
            int stfRem = SimCountTotalUsesByKind(1);
            if (duessel && (duessel->pClassData->attributes & CA_PROMOTED) && duessel->level >= 10) promoEnd++;
            if (cormag  && (cormag->pClassData->attributes & CA_PROMOTED)  && cormag->level  >= 10) promoEnd++;
            if (gerik   && (gerik->pClassData->attributes & CA_PROMOTED)   && gerik->level   >= 10) promoEnd++;
            if (amelia  && (amelia->pClassData->attributes & CA_PROMOTED)  && amelia->level  >= 10) promoEnd++;
            if (promoEnd >= 2 && wpnRem > 0 && stfRem > 0)
                out->anchorsReached++;
            else if (firstMissedAnchor == NULL)
                firstMissedAnchor = "anchor_h_unattainable";
        }

        /* Follow the REAL parsed MNC2 / MNC4 transition from this chapter's endingSceneEvents! */
        EXPECT(ScanEndingTransitions(ch, grp->endingSceneEvents, &trScan) == 1);
        EXPECT(trScan.hasSelfLoop == 0);
        if (ch == GRADO_CHAPTER_CHFINAL)
        {
            EXPECT(trScan.mnc4Count == 1 && trScan.mnc2Count == 0);
            break;
        }
        else if (kChapters[i].nextOptionalCh >= 0)
        {
            u16 optOpen = 0;
            int foundMandatory = 0, k;
            EXPECT(trScan.mnc2Count == 2 && trScan.mnc4Count == 0);
            if (ch == GRADO_CHAPTER_CH05)
                GradoState_ReadSymbol(GRADO_FLAG_CH05X_OPEN, GRADO_CHAPTER_CH05, &optOpen);
            else if (ch == GRADO_CHAPTER_CH18)
                GradoState_ReadSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH18, &optOpen);
            EXPECT(optOpen == 0);
            for (k = 0; k < trScan.mnc2Count; k++)
            {
                if (trScan.mnc2Dests[k] == (u16)kChapters[i].nextMandatoryCh)
                {
                    curCh = (u8)trScan.mnc2Dests[k];
                    foundMandatory = 1;
                    break;
                }
            }
            EXPECT(foundMandatory == 1);
        }
        else
        {
            EXPECT(trScan.mnc2Count == 1 && trScan.mnc4Count == 0);
            curCh = (u8)trScan.mnc2Dests[0];
            EXPECT(curCh == (u8)kChapters[i].nextMandatoryCh);
        }
    }

    sUseControlledRn = 1;
    EXPECT(visitedCount == 20);

    /* Verify all 4 unpromoted staff EXP rates (Heal=11, Mend=12, Physic=22, Restore=20) were exercised */
    if (simFlags == 0)
        EXPECT(staffExpSpotChecked[0] && staffExpSpotChecked[1] && staffExpSpotChecked[2] && staffExpSpotChecked[3]);

    out->totalExp = out->combatExp + out->staffExp;
    out->weaponUsesRemaining = SimCountTotalUsesByKind(0);
    out->staffUsesRemaining  = SimCountTotalUsesByKind(1);
    out->lockpickUsesRemaining = SimCountTotalUsesByKind(3);
    {
        struct Unit * reinEnd = GetUnitFromCharId(GRADO_CHAR_REIN);
        int lpSlot = (reinEnd != NULL) ? GetUnitItemSlot(reinEnd, ITEM_LOCKPICK) : -1;
        out->reinLockpickUsesRemaining = (lpSlot >= 0) ? GetItemUses(reinEnd->items[lpSlot]) : 0;
    }
    out->goldRemaining = gPlaySt.partyGoldAmount;
    if (out->anchorsReached == 8 && out->weaponUsesRemaining > 0 && out->staffUsesRemaining > 0
        && out->shopPurchasesFailed == 0 && out->chestsBlockedNoOpener == 0
        && out->chestsUnregisteredFallback == 0)
    {
        out->ok = 1;
    }
    else
    {
        out->ok = 0;
        if (out->staffUsesRemaining <= 0 && out->healsExecuted == 0)
            out->failReason = "healing_supply_exhausted";
        else if (out->shopPurchasesFailed > 0)
            out->failReason = "insufficient_gold";
        else if (firstMissedAnchor != NULL)
            out->failReason = firstMissedAnchor;
        else if (out->chestsUnregisteredFallback > 0)
            out->failReason = "chest_registration_missing";
        else if (out->chestsBlockedNoOpener > 0)
            out->failReason = "chest_opener_or_key_missing";
        else
            out->failReason = "supply_or_anchor_unmet";
    }
}

static void RunTestNoGrindPolicyAndExpBudget(void)
{
    int i;
    struct NoGrindSimReport simNorm, simNoHeal, simNoGold, simUnkillable, simNoWeapons, simNoKeys;

    /* 1. Exact MNC2(dest) / MNC4 destination validation across ALL 22 chapters (Finding 1 / 4945614953) */
    for (i = 0; i < 22; i++)
    {
        const struct ChapterEventGroup * grp = GetChapterEventDataPointer(kChapters[i].ch);

        /* REAL providers/worldmap_path.c::GetBattleMapKind() == BATTLEMAP_KIND_STORY on all 22 chapters! */
        ResetWorld(kChapters[i].ch, 0, 1);
        EXPECT(GetBattleMapKind() == BATTLEMAP_KIND_STORY);
        sStoryMapChaptersVerified++;

        /* Validate exact MNC2 destination operand(s) (incl. both optional-chapter branches) & MNC4 */
        EXPECT(ValidateEndingTransition(
            kChapters[i].ch,
            grp->endingSceneEvents,
            kChapters[i].nextMandatoryCh,
            kChapters[i].nextOptionalCh,
            (kChapters[i].ch == GRADO_CHAPTER_CHFINAL) ? 1 : 0) == 1);
        sLinearTransitionsVerified++;
    }

    /* Execute BOTH runtime optional-chapter branches through RunEventScr (CH-05 & CH-18) */
    {
        struct ExecTrace tr;
        int dirMenu[2] = { 1, 0 }; /* AUTONOMY + Confirm YES */

        /* CH-05 with GRADO_FLAG_CH05X_OPEN == 0 -> MNC2(GRADO_CHAPTER_CH06) */
        ResetWorld(GRADO_CHAPTER_CH05, 0, 1);
        GradoCh05_InitOpeningState();
        memset(&tr, 0, sizeof(tr));
        RunEventScr(gGradoCh05Events.endingSceneEvents, &tr);
        EXPECT(tr.hitMnc2 == 1 && tr.mnc2Dest == GRADO_CHAPTER_CH06 && tr.hitMnc4 == 0);
        sOptionalBranchesVerified++;

        /* CH-05 with GRADO_FLAG_CH05X_OPEN == 1 -> MNC2(GRADO_CHAPTER_CH05X) */
        ResetWorld(GRADO_CHAPTER_CH05, 0, 1);
        GradoCh05_InitOpeningState();
        GradoCh05_SalvageLyonBox();
        memset(&tr, 0, sizeof(tr));
        RunEventScr(gGradoCh05Events.endingSceneEvents, &tr);
        EXPECT(tr.hitMnc2 == 1 && tr.mnc2Dest == GRADO_CHAPTER_CH05X && tr.hitMnc4 == 0);
        sOptionalBranchesVerified++;

        /* CH-18 with GRADO_FLAG_CH18X_OPEN == 0 -> MNC2(GRADO_CHAPTER_CHFINAL) */
        ResetWorld(GRADO_CHAPTER_CH18, 0, 1);
        GradoCh18_InitOpeningState();
        QueueMenus(dirMenu, 2);
        memset(&tr, 0, sizeof(tr));
        RunEventScr(gGradoCh18Events.endingSceneEvents, &tr);
        EXPECT(tr.hitMnc2 == 1 && tr.mnc2Dest == GRADO_CHAPTER_CHFINAL && tr.hitMnc4 == 0);
        sOptionalBranchesVerified++;

        /* CH-18 with GRADO_FLAG_CH18X_OPEN == 1 -> MNC2(GRADO_CHAPTER_CH18X) */
        ResetWorld(GRADO_CHAPTER_CH18, 0, 1);
        GradoCh18_InitOpeningState();
        GradoState_WriteSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH18, 1);
        QueueMenus(dirMenu, 2);
        memset(&tr, 0, sizeof(tr));
        RunEventScr(gGradoCh18Events.endingSceneEvents, &tr);
        EXPECT(tr.hitMnc2 == 1 && tr.mnc2Dest == GRADO_CHAPTER_CH18X && tr.hitMnc4 == 0);
        sOptionalBranchesVerified++;
    }

    /* Negative controls for MNC2 validator: wrong destination, self-loop, and broken optional branch */
    {
        static const EventScr kBadWrongDest[] = { MNC2(GRADO_CHAPTER_CH09) ENDA };
        static const EventScr kBadSelfLoop[]  = { MNC2(GRADO_CHAPTER_CH06) ENDA };
        static const EventScr kBadOptBranch[] = { MNC2(GRADO_CHAPTER_CH05X) MNC2(GRADO_CHAPTER_CH07) ENDA };

        EXPECT(ValidateEndingTransition(GRADO_CHAPTER_CH05X, kBadWrongDest, GRADO_CHAPTER_CH06, -1, 0) == 0);
        sMnc2NegControlsVerified++;
        EXPECT(ValidateEndingTransition(GRADO_CHAPTER_CH06, kBadSelfLoop, GRADO_CHAPTER_CH07, -1, 0) == 0);
        sMnc2NegControlsVerified++;
        EXPECT(ValidateEndingTransition(GRADO_CHAPTER_CH05, kBadOptBranch, GRADO_CHAPTER_CH06, GRADO_CHAPTER_CH05X, 0) == 0);
        sMnc2NegControlsVerified++;
    }

    /* 2. Focused unit control for deployment exclusion (Finding 2 / 4945615013):
     *    benched (US_NOT_DEPLOYED) healers and fighters MUST NOT participate in healing or combat! */
    {
        struct Unit * amelia;
        struct Unit * natasha;
        struct Unit * duessel;
        struct NoGrindSimReport benchRep;
        int spot[4] = { 0, 0, 0, 0 };

        ResetWorld(CHAPTER_L_PROLOGUE, 0, 1);
        GradoCh00_InitOpeningState();
        amelia  = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        natasha = GetUnitFromCharId(GRADO_CHAR_NATASHA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        EXPECT(amelia != NULL && natasha != NULL && duessel != NULL);

        /* Injure Amelia, bench Natasha -> SimPerformRealStaffAction MUST refuse benched Natasha! */
        amelia->curHP = 5;
        natasha->state |= US_NOT_DEPLOYED;
        memset(&benchRep, 0, sizeof(benchRep));
        EXPECT(SimPerformRealStaffAction(amelia, CHAPTER_L_PROLOGUE, 0, 0, spot, &benchRep) == 0);
        EXPECT(amelia->curHP == 5 && benchRep.healsExecuted == 0);

        /* Redeploy Natasha -> healing succeeds immediately! */
        natasha->state &= ~US_NOT_DEPLOYED;
        EXPECT(SimPerformRealStaffAction(amelia, CHAPTER_L_PROLOGUE, 0, 0, spot, &benchRep) == 1);
        EXPECT(amelia->curHP > 5 && benchRep.healsExecuted == 1);

        /* Strip Amelia's weapons and bench Duessel -> Phase 3 combat MUST fail weapon_supply_exhausted! */
        UnitClearInventory(amelia);
        duessel->state |= US_NOT_DEPLOYED;
        memset(&benchRep, 0, sizeof(benchRep));
        EXPECT(SimChapterPhase3_CombatAndHealing(CHAPTER_L_PROLOGUE, 0, spot, &benchRep) == 0);
        EXPECT(benchRep.failReason != NULL && strcmp(benchRep.failReason, "weapon_supply_exhausted") == 0);
        sNoGrindBenchExclusionNegVerified = 1;
    }

    /* 3. Focused unit controls for REAL linked src/bmbattle.c + src/rng.c combat (Finding 3 / 4945615058):
     *    (a) Miss control: high-RN InitRN seed causes BattleRoll2RN miss (0 dmg, 0 kill) despite Hit > 0!
     *    (b) Nosferatu HP-drain control: CH-12 Newlyon's ITEM_DARK_NOSFERATU counter heals him via
     *        real bmbattle.c BATTLE_HIT_ATTR_HPSTEAL! */
    {
        s32 s, missSeed = -1, hitSeed = -1;
        struct Unit * amelia;
        struct Unit * foe;
        struct Unit * newlyon;

        sUseControlledRn = 0;

        /* Find real InitRN seed whose first 2RN roll averages >= 92 (forces miss when Hit < 92) */
        for (s = 1; s < 2000; s++)
        {
            int r1, r2;
            InitRN(s);
            r1 = __real_NextRN_100();
            r2 = __real_NextRN_100();
            if (((r1 + r2) / 2) >= 92)
            {
                missSeed = s;
                break;
            }
        }
        EXPECT(missSeed > 0);

        /* (a) Miss control: 1-HP enemy that would die if hit, attacked with positive Hit (< 92) */
        ResetWorld(CHAPTER_L_PROLOGUE, 0, 1);
        GradoCh00_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        foe = GetUnit(FACTION_RED + 1);
        EXPECT(amelia != NULL && foe != NULL);
        amelia->items[0] = (u16)MakeNewItem(ITEM_LANCE_STEEL); /* lower Hit (~70-80%), high damage */
        amelia->items[1] = 0;
        amelia->ranks[ITYPE_LANCE] = WPN_EXP_D;
        amelia->spd = 4; /* prevent follow-up so strike 0 alone decides the round */
        foe->spd = 4;
        foe->curHP = 1;  /* lethal if hit, survives only on a genuine BattleRoll2RN miss! */
        PlaceAttackerAtRange(amelia, foe, 1);

        InitRN(missSeed);
        gActionData.scriptedBattleHits = 0;
        BattleGenerateReal(amelia, foe);
        EXPECT(gBattleActor.battleEffectiveHitRate > 0 && gBattleActor.battleEffectiveHitRate < 92);
        EXPECT(gBattleActor.battleAttack > gBattleTarget.battleDefense);
        EXPECT((gBattleHitArray[0].attributes & BATTLE_HIT_ATTR_MISS) != 0);
        EXPECT(gBattleHitArray[0].hpChange == 0);
        EXPECT(gBattleTarget.unit.curHP == 1);
        EXPECT(gBattleActor.weapon == gBattleActor.weaponBefore);
        sNoGrindMissControlVerified = 1;

        /* Find real InitRN seed where both strike 0 (2RN hit, 1RN no-crit) and strike 1 (2RN hit, 1RN no-crit) land */
        for (s = 1; s < 4000; s++)
        {
            int a1, a2, ac, b1, b2, bc;
            InitRN(s);
            a1 = __real_NextRN_100(); a2 = __real_NextRN_100(); ac = __real_NextRN_100();
            b1 = __real_NextRN_100(); b2 = __real_NextRN_100(); bc = __real_NextRN_100();
            if (((a1 + a2) / 2) < 40 && ac > 60 && ((b1 + b2) / 2) < 40 && bc > 60)
            {
                hitSeed = s;
                break;
            }
        }
        EXPECT(hitSeed > 0);

        /* (b) Nosferatu HP-drain control against REAL CH-12 Newlyon (ITEM_DARK_NOSFERATU)! */
        ResetWorld(GRADO_CHAPTER_CH12, 0, 1);
        GradoCh12_InitOpeningState();
        amelia  = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        newlyon = GetUnitFromCharId(GRADO_CHAR_BOSS_NEWLYON);
        EXPECT(amelia != NULL && newlyon != NULL);
        EXPECT(GetItemIndex(newlyon->items[0]) == ITEM_DARK_NOSFERATU);
        EXPECT(GetItemWeaponEffect(newlyon->items[0]) == WPN_EFFECT_HPDRAIN);

        /* Configure Amelia so her strike deals positive non-lethal damage without doubling,
         * and Newlyon's Nosferatu counter lands for positive damage and heals Newlyon! */
        amelia->maxHP = 40;
        amelia->curHP = 40;
        amelia->pow = 18;
        amelia->skl = 16;
        amelia->spd = (s8)(newlyon->spd - 2); /* single strike each way (account for Nosferatu Wt penalty) */
        amelia->res = 4;
        amelia->ranks[ITYPE_LANCE] = WPN_EXP_B;
        amelia->items[0] = (u16)MakeNewItem(ITEM_LANCE_IRON);
        amelia->items[1] = 0;
        PlaceAttackerAtRange(amelia, newlyon, 1);

        {
            int newlyonHpBefore = newlyon->curHP;
            int d1 = 0, drainDmg = 0, sawHpSteal = 0;
            struct BattleHit * hit;

            InitRN(hitSeed);
            gActionData.scriptedBattleHits = 0;
            BattleGenerateReal(amelia, newlyon);

            for (hit = gBattleHitArray; !(hit->info & BATTLE_HIT_INFO_END); hit++)
            {
                if (!(hit->info & BATTLE_HIT_INFO_RETALIATION))
                {
                    EXPECT(!(hit->attributes & BATTLE_HIT_ATTR_MISS));
                    d1 += hit->hpChange;
                }
                else
                {
                    EXPECT(!(hit->attributes & BATTLE_HIT_ATTR_MISS));
                    if (hit->attributes & BATTLE_HIT_ATTR_HPSTEAL)
                        sawHpSteal = 1;
                    drainDmg += hit->hpChange;
                }
            }
            EXPECT(d1 > 0 && d1 < newlyonHpBefore);
            EXPECT(sawHpSteal == 1 && drainDmg > 0);
            EXPECT(gBattleTarget.unit.curHP == ClampStat(newlyonHpBefore - d1 + drainDmg, 0, newlyon->maxHP));
            EXPECT(gBattleTarget.unit.curHP > newlyonHpBefore - d1);
            sNoGrindNosferatuDrainControlVerified = 1;
        }

        sUseControlledRn = 1;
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
            BuildExpectedPartyUnit(&healer, GRADO_CHAR_NATASHA, CLASS_CLERIC, 5, 0, 0);
            memset(&bu, 0, sizeof(bu));
            memset(gBattleHitArray, 0, sizeof(gBattleHitArray));
            bu.unit = healer;
            bu.weapon = (u16)MakeNewItem(kStaffChecks[s].staff);
            EXPECT(GetBattleUnitStaffExp(&bu) == kStaffChecks[s].expectExp);
        }
    }

    /* Positive control: Chronological 4-phase real-combat, deploy-capped, MNC2-followed simulation! */
    SimulateMandatoryNoGrindPath(0, &simNorm);
    if (!simNorm.ok)
        fprintf(stderr, "No-grind simulation failed: reason=%s anchors=%d combatExp=%d staffExp=%d hpLost=%d hpHealed=%d wpnRem=%d stfRem=%d\n",
            simNorm.failReason ? simNorm.failReason : "unknown",
            simNorm.anchorsReached, simNorm.combatExp, simNorm.staffExp,
            simNorm.hpLostTotal, simNorm.hpHealedTotal,
            simNorm.weaponUsesRemaining, simNorm.staffUsesRemaining);
    EXPECT(simNorm.ok == 1);
    EXPECT(simNorm.anchorsReached == 8);
    EXPECT(simNorm.deployCapChaptersEnforced == 20);
    EXPECT(simNorm.ch09PreBattleDeployed == 9);
    EXPECT(simNorm.ch08KrahlFoughtBeforeClear == 1);
    EXPECT(simNorm.ch08PostClearRewardsDeferred == 1);
    EXPECT(simNorm.enemiesDefeated >= 100);
    EXPECT(simNorm.bossesDefeated >= 12);
    EXPECT(simNorm.combatExp > 0 && simNorm.staffExp > 0);
    EXPECT(simNorm.hpLostTotal > 0 && simNorm.hpHealedTotal > 0);
    EXPECT(simNorm.hpHealedTotal <= simNorm.hpLostTotal + simNorm.hpLevelUpGapTotal);
    EXPECT(simNorm.healsExecuted > 0 && simNorm.staffUsesConsumed == simNorm.healsExecuted);
    EXPECT(simNorm.weaponUsesConsumed > 0 && simNorm.weaponUsesRemaining > 0 && simNorm.staffUsesRemaining > 0);
    EXPECT(simNorm.goldEarned == sMandatoryOnlyFinalGold);
    EXPECT(simNorm.goldSpent > 0 && simNorm.goldRemaining == simNorm.goldEarned - simNorm.goldSpent);
    EXPECT(simNorm.chestsOpened == 15 && simNorm.chestsBlockedNoOpener == 0
        && simNorm.chestsUnregisteredFallback == 0);
    EXPECT(simNorm.lockpickUsesConsumed == 13);
    EXPECT(simNorm.reinLockpickUsesRemaining == 2); /* Rein's real 15-use Lockpick dropped 15 -> 2 */
    EXPECT(simNorm.lockpickUsesRemaining == 32);    /* 45 acquired (Rein+CH04+Colm) - 13 consumed = 32 */
    EXPECT(simNorm.chestKeyUsesConsumed == 2 && simNorm.chestKeyGoldSpent == 300u);
    EXPECT(simNorm.chestPromoItemsAcquired == 5);
    EXPECT(simNorm.ch04SeparateRouteVerified == 1);

    sMandatoryEnemyCount              = simNorm.enemiesDefeated;
    sMandatoryBossCount               = simNorm.bossesDefeated;
    sNoGrindCombatExp                 = simNorm.combatExp;
    sNoGrindStaffExp                  = simNorm.staffExp;
    sTotalNoGrindExpBudget            = simNorm.totalExp;
    sNoGrindHealsExecuted             = simNorm.healsExecuted;
    sNoGrindHpLostTotal               = simNorm.hpLostTotal;
    sNoGrindHpLevelUpGapTotal         = simNorm.hpLevelUpGapTotal;
    sNoGrindHpHealedTotal             = simNorm.hpHealedTotal;
    sNoGrindWeaponUsesConsumed        = simNorm.weaponUsesConsumed;
    sNoGrindStaffUsesConsumed         = simNorm.staffUsesConsumed;
    sNoGrindGoldSpent                 = simNorm.goldSpent;
    sNoGrindGoldRemaining             = simNorm.goldRemaining;
    sNoGrindAnchorBandsReached        = simNorm.anchorsReached;
    sNoGrindDeployCapChaptersEnforced = simNorm.deployCapChaptersEnforced;
    sNoGrindCh09PreBattleDeployed     = simNorm.ch09PreBattleDeployed;
    sNoGrindMissesObserved            = simNorm.missesObserved;
    sNoGrindHpDrainHitsObserved       = simNorm.hpDrainHitsObserved;
    sCh08KrahlFoughtBeforeClear       = simNorm.ch08KrahlFoughtBeforeClear;
    sCh08PostClearRewardsDeferred     = simNorm.ch08PostClearRewardsDeferred;
    sNoGrindChestsOpened              = simNorm.chestsOpened;
    sNoGrindLockpickUsesConsumed      = simNorm.lockpickUsesConsumed;
    sNoGrindChestKeyUsesConsumed      = simNorm.chestKeyUsesConsumed;
    sNoGrindChestKeyGoldSpent         = simNorm.chestKeyGoldSpent;
    sNoGrindCh04SeparateRouteVerified = simNorm.ch04SeparateRouteVerified;
    sResourceBudgetSimPassed          = 1;

    /* Focused negative controls for Review 6371464802 Finding 1 (4946076062) on the no-grind
     * chest collector: removing CH-12 (15,2)'s registration (either from Grado_TryDispatchScriptedChest
     * while LOCA remains, OR from a filtered locationBasedEvents) MUST fail to credit ITEM_MASTERSEAL! */
    {
        static const struct UnitDefinition kTestReinCh12[] = {
            {
                .charIndex = GRADO_CHAR_REIN,
                .classIndex = CLASS_THIEF,
                .allegiance = FACTION_ID_BLUE,
                .level = 5,
                .xPosition = 8,
                .yPosition = 9,
                .items = { ITEM_SWORD_IRON, ITEM_LOCKPICK },
            },
            { 0 },
        };
        EventListScr filteredCh12Loc[32];
        struct NoGrindSimReport repMiss;
        struct Unit * rein;

        /* (a) Missing Grado_TryDispatchScriptedChest registration for CH-12 (15,2) while LOCA remains */
        ResetWorld(GRADO_CHAPTER_CH12, 0, 1);
        GradoCh12_InitOpeningState();
        LoadUnits(kTestReinCh12);
        rein = GetUnitFromCharId(GRADO_CHAR_REIN);
        EXPECT(rein != NULL && SimIsUnitActiveOnMap(rein));
        memset(&repMiss, 0, sizeof(repMiss));
        sVanillaChestOpeningCalls = 0;
        sSuppressChestDispatch = 1;
        sSuppressChestDispatchCh = GRADO_CHAPTER_CH12;
        sSuppressChestDispatchX = 21;
        sSuppressChestDispatchY = 2;
        SimOpenChapterChests(GRADO_CHAPTER_CH12, 0, &repMiss);
        sSuppressChestDispatch = 0;
        EXPECT(sVanillaChestOpeningCalls == 1);
        EXPECT(repMiss.chestsOpened == 2 && repMiss.chestsUnregisteredFallback == 1);
        EXPECT(SimConvoyCountItemId(ITEM_ELYSIANWHIP) == 1);
        EXPECT(gPlaySt.partyGoldAmount == 1500u);
        EXPECT(SimConvoyCountItemId(ITEM_MASTERSEAL) == 0);
        EXPECT(SimCountUnitItemId(rein, ITEM_MASTERSEAL) == 0);

        /* Full 20-chapter no-grind simulation with CH-12 (15,2) dispatcher registration removed
         * MUST fail (chest_registration_missing) and credit only 4/5 chest promo items! */
        sVanillaChestOpeningCalls = 0;
        sSuppressChestDispatch = 1;
        sSuppressChestDispatchCh = GRADO_CHAPTER_CH12;
        sSuppressChestDispatchX = 21;
        sSuppressChestDispatchY = 2;
        SimulateMandatoryNoGrindPath(0, &repMiss);
        sSuppressChestDispatch = 0;
        EXPECT(repMiss.ok == 0);
        EXPECT(repMiss.chestsUnregisteredFallback == 1 && repMiss.chestsOpened == 14);
        EXPECT(repMiss.chestPromoItemsAcquired == 4);
        EXPECT(sVanillaChestOpeningCalls == 1);

        /* (b) Missing LOCA registration via filtered locationBasedEvents omitting CH-12 (15,2) */
        ResetWorld(GRADO_CHAPTER_CH12, 0, 1);
        GradoCh12_InitOpeningState();
        LoadUnits(kTestReinCh12);
        rein = GetUnitFromCharId(GRADO_CHAR_REIN);
        EXPECT(rein != NULL && SimIsUnitActiveOnMap(rein));
        EXPECT(BuildFilteredLocationEventsWithoutChest(GRADO_CHAPTER_CH12, 21, 2, filteredCh12Loc, 32) == 1);
        sOverrideLocEventsChapter = GRADO_CHAPTER_CH12;
        sOverrideLocEvents = filteredCh12Loc;

        rein->xPos = 21; rein->yPos = 2;
        gActiveUnit = rein;
        EXPECT(IsThereClosedChestAt(21, 2) == false);
        EXPECT(CanUnitUseChestKeyItem(rein) == FALSE);
        EXPECT(ChestCommandUsability(NULL, 0) == MENU_NOTSHOWN);

        memset(&repMiss, 0, sizeof(repMiss));
        EXPECT(SimTryOpenChestAt(GRADO_CHAPTER_CH12, 21, 2, 0, &repMiss) == 0);
        EXPECT(GetItemUses(rein->items[1]) == 15); /* key untouched because chest refused */
        SimOpenChapterChests(GRADO_CHAPTER_CH12, 0, &repMiss);
        EXPECT(repMiss.chestsOpened == 2);
        EXPECT(SimConvoyCountItemId(ITEM_ELYSIANWHIP) == 1);
        EXPECT(gPlaySt.partyGoldAmount == 1500u);
        EXPECT(SimConvoyCountItemId(ITEM_MASTERSEAL) == 0);
        EXPECT(SimCountUnitItemId(rein, ITEM_MASTERSEAL) == 0);

        /* Full 20-chapter no-grind simulation against filtered CH-12 locationBasedEvents
         * MUST NOT credit CH-12's Master Seal (chestsOpened 15->14, chestPromoItems 5->4)! */
        SimulateMandatoryNoGrindPath(0, &repMiss);
        sOverrideLocEvents = NULL;
        sOverrideLocEventsChapter = 0xFF;
        EXPECT(repMiss.chestsOpened == 14 && repMiss.chestPromoItemsAcquired == 4);
    }

    /* Focused negative & positive controls for Review 6371464802 Finding 2 (4946076157):
     * legal deployed opener, production ChestCommandUsability / PickCommandUsability predicates,
     * key/lockpick consumption without save/restore, and shop Chest Key purchase cost! */
    {
        static const struct UnitDefinition kTestReinCh12[] = {
            {
                .charIndex = GRADO_CHAR_REIN,
                .classIndex = CLASS_THIEF,
                .allegiance = FACTION_ID_BLUE,
                .level = 10,
                .xPosition = 8,
                .yPosition = 9,
                .items = { ITEM_SWORD_IRON, ITEM_LOCKPICK },
            },
            { 0 },
        };
        struct NoGrindSimReport repKey;
        struct Unit * amelia;
        struct Unit * rein;

        /* (a) Deployed CLASS_THIEF with 0 Lockpicks & 0 Chest Keys -> blocked on both Master Seal & Gold */
        ResetWorld(GRADO_CHAPTER_CH12, 0, 1);
        GradoCh12_InitOpeningState();
        LoadUnits(kTestReinCh12);
        rein = GetUnitFromCharId(GRADO_CHAR_REIN);
        EXPECT(rein != NULL);
        rein->items[1] = 0; /* remove Lockpick */
        UnitRemoveInvalidItems(rein);
        rein->xPos = 21; rein->yPos = 2;
        gActiveUnit = rein;
        EXPECT(ChestCommandUsability(NULL, 0) == MENU_NOTSHOWN);
        EXPECT(PickCommandUsability(NULL, 0) == MENU_NOTSHOWN);
        memset(&repKey, 0, sizeof(repKey));
        SimOpenChapterChests(GRADO_CHAPTER_CH12, 0, &repKey);
        EXPECT(repKey.chestsOpened == 0 && repKey.chestsBlockedNoOpener == 3);
        EXPECT(SimConvoyCountItemId(ITEM_MASTERSEAL) == 0);
        EXPECT(gPlaySt.partyGoldAmount == 0u);

        /* (b) Benched Thief WITH Lockpick + deployed non-Thief (Amelia) WITH Lockpick -> STILL blocked! */
        ResetWorld(GRADO_CHAPTER_CH12, 0, 1);
        GradoCh12_InitOpeningState();
        LoadUnits(kTestReinCh12);
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        rein   = GetUnitFromCharId(GRADO_CHAR_REIN);
        EXPECT(amelia != NULL && rein != NULL);
        rein->state |= US_NOT_DEPLOYED; /* bench Thief */
        UnitClearInventory(amelia);
        EXPECT(UnitAddItem(amelia, MakeNewItem(ITEM_LOCKPICK)) == TRUE);
        amelia->xPos = 21; amelia->yPos = 2;
        gActiveUnit = amelia;
        EXPECT(GetUnitKeyItemSlotForTerrain(amelia, TERRAIN_CHEST_FULL) < 0);
        EXPECT(ChestCommandUsability(NULL, 0) == MENU_NOTSHOWN);
        memset(&repKey, 0, sizeof(repKey));
        SimOpenChapterChests(GRADO_CHAPTER_CH12, 0, &repKey);
        EXPECT(repKey.chestsOpened == 0 && repKey.chestsBlockedNoOpener == 3);
        EXPECT(SimConvoyCountItemId(ITEM_MASTERSEAL) == 0);
        EXPECT(gPlaySt.partyGoldAmount == 0u);

        /* (c) CH-15 Temple Vendor Chest Key purchase: 299G (< 300G) blocks chest; 300G buys & consumes key! */
        ResetWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        gPlaySt.partyGoldAmount = 299u;
        memset(&repKey, 0, sizeof(repKey));
        EXPECT(SimTryOpenChestAt(GRADO_CHAPTER_CH15, 20, 2, 0, &repKey) == 0);
        EXPECT(repKey.chestsOpened == 0 && repKey.chestsBlockedNoOpener == 1);
        EXPECT(gPlaySt.partyGoldAmount == 299u);
        EXPECT(SimConvoyCountItemId(ITEM_STAFF_PHYSIC) == 0);

        gPlaySt.partyGoldAmount = 300u;
        memset(&repKey, 0, sizeof(repKey));
        EXPECT(SimTryOpenChestAt(GRADO_CHAPTER_CH15, 20, 2, 0, &repKey) == 1);
        EXPECT(repKey.chestsOpened == 1 && repKey.chestKeyUsesConsumed == 1);
        EXPECT(repKey.goldSpent == 300u && repKey.chestKeyGoldSpent == 300u);
        EXPECT(gPlaySt.partyGoldAmount == 1200u); /* 300G - 300G key + 1200G CH-15 chest reward */
        EXPECT(SimCountUnitItemId(amelia, ITEM_CHESTKEY) == 0); /* permanently consumed, never restored */
        EXPECT(SimConvoyCountItemId(ITEM_STAFF_PHYSIC) == 1);

        /* (d) Promoted CLASS_ROGUE passes real PickCommandUsability with 0 keys; unpromoted Thief does NOT */
        ResetWorld(GRADO_CHAPTER_CH12, 0, 1);
        GradoCh12_InitOpeningState();
        LoadUnits(kTestReinCh12);
        rein = GetUnitFromCharId(GRADO_CHAR_REIN);
        EXPECT(rein != NULL);
        UnitClearInventory(rein);
        rein->xPos = 21; rein->yPos = 2;
        gActiveUnit = rein;
        EXPECT(PickCommandUsability(NULL, 0) == MENU_NOTSHOWN);
        EXPECT(gPromoJidLut[CLASS_THIEF][1] == CLASS_ROGUE);
        ApplyUnitPromotion(rein, CLASS_ROGUE);
        EXPECT(PickCommandUsability(NULL, 0) == MENU_ENABLED);
        memset(&repKey, 0, sizeof(repKey));
        EXPECT(SimTryOpenChestAt(GRADO_CHAPTER_CH12, 21, 2, 0, &repKey) == 1);
        EXPECT(repKey.roguePicksExecuted == 1 && repKey.lockpickUsesConsumed == 0 && repKey.chestKeyUsesConsumed == 0);
        EXPECT(SimConvoyCountItemId(ITEM_MASTERSEAL) == 1);

        sNoGrindNoKeyOpenerNegControlsVerified = 1;
    }

    /* Negative control 1: Stripping healing supplies MUST cause the simulation to fail on lethal HP! */
    SimulateMandatoryNoGrindPath(SIM_FLAG_STRIP_HEALING, &simNoHeal);
    EXPECT(simNoHeal.ok == 0);
    EXPECT(simNoHeal.failReason != NULL && strcmp(simNoHeal.failReason, "healing_supply_exhausted") == 0);
    sNoGrindStripHealingNegFailed = 1;
    sNoGrindStripHealingReason = simNoHeal.failReason;

    /* Negative control 2: Stripping chapter gold MUST fail planned shop restocks and exhaust
     * free healing staves mid-campaign (forcing emergency medicine fallback & lower remaining supply)! */
    SimulateMandatoryNoGrindPath(SIM_FLAG_STRIP_GOLD, &simNoGold);
    EXPECT(simNoGold.ok == 0);
    EXPECT(simNoGold.goldSpent == 0);
    EXPECT(simNoGold.failReason != NULL);
    EXPECT(simNoGold.shopPurchasesFailed > 0
        || strcmp(simNoGold.failReason, "healing_supply_exhausted") == 0
        || strcmp(simNoGold.failReason, "weapon_supply_exhausted") == 0);
    EXPECT(simNoGold.vulneraryUsesConsumed > 0 || strcmp(simNoGold.failReason, "healing_supply_exhausted") == 0);
    EXPECT(simNoGold.staffUsesRemaining < simNorm.staffUsesRemaining);
    EXPECT(strcmp(simNoGold.failReason, "insufficient_gold") == 0
        || strcmp(simNoGold.failReason, "weapon_supply_exhausted") == 0
        || strcmp(simNoGold.failReason, "healing_supply_exhausted") == 0
        || strcmp(simNoGold.failReason, "enemy_unkillable") == 0);
    sNoGrindStripGoldNegFailed = 1;
    sNoGrindStripGoldReason = simNoGold.failReason;

    /* Negative control 3 (Finding 3): Unkillable enemy (def=99, res=99) MUST fail immediately with 0 combat EXP! */
    SimulateMandatoryNoGrindPath(SIM_FLAG_UNKILLABLE_ENEMY, &simUnkillable);
    EXPECT(simUnkillable.ok == 0);
    EXPECT(simUnkillable.failReason != NULL && strcmp(simUnkillable.failReason, "enemy_unkillable") == 0);
    EXPECT(simUnkillable.combatExp == 0 && simUnkillable.enemiesDefeated == 0);
    sNoGrindUnkillableNegFailed = 1;
    sNoGrindUnkillableReason = simUnkillable.failReason;
    sNoGrindUnkillableCombatExp = simUnkillable.combatExp;

    /* Negative control 4 (Finding 3): Party stripped of all usable weapons MUST fail immediately with 0 combat EXP! */
    SimulateMandatoryNoGrindPath(SIM_FLAG_STRIP_WEAPONS, &simNoWeapons);
    EXPECT(simNoWeapons.ok == 0);
    EXPECT(simNoWeapons.failReason != NULL && strcmp(simNoWeapons.failReason, "weapon_supply_exhausted") == 0);
    EXPECT(simNoWeapons.combatExp == 0 && simNoWeapons.enemiesDefeated == 0);
    sNoGrindStripWeaponsNegFailed = 1;
    sNoGrindStripWeaponsReason = simNoWeapons.failReason;

    /* Negative control 5 (Review 6371464802 Finding 2): Stripping all Lockpicks & Chest Keys across
     * the full 20-chapter mandatory campaign MUST block all 15 chests, forfeit all 11,000G chest gold
     * and all 5 chest promotion items, and fail resource-budget qualification! */
    SimulateMandatoryNoGrindPath(SIM_FLAG_STRIP_KEYS, &simNoKeys);
    EXPECT(simNoKeys.ok == 0);
    EXPECT(simNoKeys.chestsOpened == 0);
    EXPECT(simNoKeys.chestsBlockedNoOpener == 15);
    EXPECT(simNoKeys.chestPromoItemsAcquired == 0);
    EXPECT(simNoKeys.goldEarned == sMandatoryOnlyFinalGold - 11000u);
    EXPECT(simNoKeys.failReason != NULL);
    sNoGrindStripKeysNegFailed = 1;
    sNoGrindStripKeysChestsOpened = simNoKeys.chestsOpened;
    sNoGrindStripKeysGoldLost = sMandatoryOnlyFinalGold - simNoKeys.goldEarned;
    sNoGrindStripKeysReason = simNoKeys.failReason;
}

/* =========================================================================
 * 4b. BOUNDED LEGAL-TURN TACTICAL CLEARABILITY SUITE (Review 6372207114
 *     Finding 2 / 4946671716):
 *     Self-contained 20-mandatory-chapter chronological tactical simulation
 *     on REAL decoded .mar/.tmx terrain maps using REAL class movement cost
 *     tables, REAL UNIT_MOV(u), strict 1-action-per-turn (US_UNSELECTABLE),
 *     alternating Player & Enemy Phases, REAL turnBasedEvents execution
 *     (incl. reinforcements, defense timers, and CH-16 Turn-4 TILECHANGE
 *     fissures), real weapon/staff ranges, real linked src/bmbattle.c +
 *     src/rng.c combat, legal chest opening & shopping, and solid-wall
 *     TERRAIN_WALL_REGULAR blocked-route negative controls!
 * ========================================================================= */
struct LegalSimChapterReport
{
    int ok;
    const char * failReason;
    int turns;
    int playerPhaseActions;
    int enemyPhaseActions;
    int enemyPhaseCombats;
    int enemyBallistaShots;
    int enemyStaffCasts;
    int enemyStatusStaffHits;
    int turnEventsFired;
    int healsExecuted;
    int restoresExecuted;
    int statusSkippedTurns;
    int statusExpirations;
    int terrainHealsApplied;
    int terrainHpRestored;
    int chestsOpened;
    int hpDrainHitsObserved;
    int bossDefeated;
    int ch16FissuresOpened;
    int teleportViolations;
    int doubleActionViolations;
    int rangeViolations;
};

static int LegalAbs(int v)
{
    return (v < 0) ? -v : v;
}

static int LegalManhattan(int x1, int y1, int x2, int y2)
{
    return LegalAbs(x1 - x2) + LegalAbs(y1 - y2);
}

static int LegalInBounds(int x, int y)
{
    return (x >= 0 && y >= 0 && x < gBmMapSize.x && y < gBmMapSize.y) ? 1 : 0;
}

static int LegalIsUnitOnMap(const struct Unit * u)
{
    if (u == NULL || u->pCharacterData == NULL || u->pClassData == NULL)
        return 0;
    if ((u->state & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_RESCUED | US_BIT16)) != 0)
        return 0;
    if (u->curHP <= 0)
        return 0;
    return 1;
}

static int LegalIsStatusIncapacitated(const struct Unit * u)
{
    if (u == NULL)
        return 0;
    return (u->statusIndex == UNIT_STATUS_SLEEP
         || u->statusIndex == UNIT_STATUS_PETRIFY
         || u->statusIndex == UNIT_STATUS_13) ? 1 : 0;
}

static int LegalIsStatusRestorable(const struct Unit * u)
{
    if (u == NULL)
        return 0;
    return (u->statusIndex == UNIT_STATUS_SLEEP
         || u->statusIndex == UNIT_STATUS_SILENCED
         || u->statusIndex == UNIT_STATUS_BERSERK
         || u->statusIndex == UNIT_STATUS_PETRIFY
         || u->statusIndex == UNIT_STATUS_13
         || u->statusIndex == UNIT_STATUS_POISON) ? 1 : 0;
}

static int LegalUnitHasUsableWeaponOrStaff(struct Unit * u)
{
    int s;
    for (s = 0; s < UNIT_ITEM_COUNT; s++)
    {
        u16 item = u->items[s];
        if (item == 0)
            break;
        if (!(GetItemAttributes(item) & (IA_WEAPON | IA_STAFF | IA_LOCK_3)))
            continue;
        if (CanUnitUseWeapon(u, item) == TRUE || CanUnitUseStaff(u, item) == TRUE)
            return 1;
    }
    return 0;
}

static int LegalUnitCanUseAnyMagicOrStaff(struct Unit * u)
{
    int s;
    for (s = 0; s < UNIT_ITEM_COUNT; s++)
    {
        u16 item = u->items[s];
        if (item == 0)
            break;
        if (CanUnitUseStaff(u, item) == TRUE)
            return 1;
        if ((GetItemAttributes(item) & IA_MAGIC) != 0 && CanUnitUseWeapon(u, item) == TRUE)
            return 1;
    }
    return 0;
}

static int LegalPartyHasItemId(u16 itemId)
{
    int i, s;
    if (SimConvoyCountItemId(itemId) > 0)
        return 1;
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & (US_DEAD | US_BIT16)) != 0)
            continue;
        for (s = 0; s < UNIT_ITEM_COUNT; s++)
        {
            if (GetItemIndex(u->items[s]) == itemId && GetItemUses(u->items[s]) > 0)
                return 1;
        }
    }
    return 0;
}

static struct Unit * LegalUnitAt(int x, int y, const struct Unit * ignore)
{
    int i;
    for (i = FACTION_BLUE + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == ignore || !LegalIsUnitOnMap(u))
            continue;
        if (u->xPos == x && u->yPos == y)
            return u;
    }
    return NULL;
}

static int LegalIsHostile(const struct Unit * a, const struct Unit * b)
{
    return !AreUnitsAllied(a->index, b->index) ? 1 : 0;
}

/* Real FE8 terrain movement cost lookup from linked src/data_classes.c + data_movecost.c.
 * Returns positive step cost or -1 if impassable for `u`'s class. */
static int LegalTerrainStepCost(const struct Unit * u, int x, int y)
{
    u8 terrain;
    const s8 * movCost;
    int step;

    if (!LegalInBounds(x, y) || u == NULL || u->pClassData == NULL)
        return -1;
    terrain = gBmMapTerrain[y][x];
    if (terrain == TERRAIN_NONE || terrain >= EXPANSION_TERRAIN_MAX)
        return -1;
    movCost = u->pClassData->pMovCostTable[0];
    if (movCost == NULL)
        return -1;
    step = (int)ExpansionTerrain_GetMoveCost(movCost, terrain);
    if (step <= 0 || step >= 15)
        return -1;
    return step;
}

/* Real Dijkstra movement map bounded strictly by UNIT_MOV(u), real terrain costs,
 * and opposing-faction unit blocking (matches FE8 src/bmmap.c movement semantics). */
static void LegalComputeMoveMapFrom(
    const struct Unit * u, int startX, int startY, int maxMov, int outDist[32][32])
{
    static const int kDx[4] = { 1, -1, 0, 0 };
    static const int kDy[4] = { 0, 0, 1, -1 };
    u8 visited[32][32];
    int x, y;

    for (y = 0; y < 32; y++)
    {
        for (x = 0; x < 32; x++)
        {
            outDist[y][x] = 9999;
            visited[y][x] = 0;
        }
    }
    if (!LegalInBounds(startX, startY))
        return;

    outDist[startY][startX] = 0;
    for (;;)
    {
        int bx = -1, by = -1, bestD = 9999;
        int d;
        for (y = 0; y < gBmMapSize.y; y++)
        {
            for (x = 0; x < gBmMapSize.x; x++)
            {
                if (!visited[y][x] && outDist[y][x] < bestD)
                {
                    bestD = outDist[y][x];
                    bx = x;
                    by = y;
                }
            }
        }
        if (bx < 0 || bestD > maxMov)
            break;
        visited[by][bx] = 1;

        for (d = 0; d < 4; d++)
        {
            int nx = bx + kDx[d];
            int ny = by + kDy[d];
            int step, nd;
            struct Unit * occ;

            if (!LegalInBounds(nx, ny) || visited[ny][nx])
                continue;
            step = LegalTerrainStepCost(u, nx, ny);
            if (step < 0)
                continue;
            occ = LegalUnitAt(nx, ny, u);
            if (occ != NULL && LegalIsHostile(u, occ))
                continue;
            nd = bestD + step;
            if (nd <= maxMov && nd < outDist[ny][nx])
                outDist[ny][nx] = nd;
        }
    }
}

static int LegalCanStopOn(const struct Unit * u, int x, int y)
{
    if (!LegalInBounds(x, y))
        return 0;
    if (x == u->xPos && y == u->yPos)
        return 1;
    return (LegalUnitAt(x, y, u) == NULL) ? 1 : 0;
}

/* Independent anti-teleport verification: recomputes real Dijkstra reachability from
 * (oldX, oldY) within UNIT_MOV(u) and confirms (newX, newY) is legally reachable & unoccupied. */
static int LegalVerifyMoveStep(
    const struct Unit * u, int oldX, int oldY, int newX, int newY,
    struct LegalSimChapterReport * rep)
{
    int dist[32][32];
    int mov = UNIT_MOV(u);

    if (!LegalInBounds(newX, newY))
    {
        rep->teleportViolations++;
        return 0;
    }
    if (newX == oldX && newY == oldY)
        return 1;
    if (LegalUnitAt(newX, newY, u) != NULL)
    {
        rep->teleportViolations++;
        return 0;
    }
    LegalComputeMoveMapFrom(u, oldX, oldY, mov, dist);
    if (dist[newY][newX] > mov)
    {
        rep->teleportViolations++;
        return 0;
    }
    return 1;
}

/* Reverse Dijkstra over real terrain movement costs from any target tile(s) marked in
 * targetMask[y][x] != 0. Guides units cleanly around walls, cliffs, rivers, and fissures! */
static void LegalComputeGlobalDistToTargets(
    const struct Unit * u, const u8 targetMask[32][32], int allowTargetOccupied, int outDist[32][32])
{
    static const int kDx[4] = { 1, -1, 0, 0 };
    static const int kDy[4] = { 0, 0, 1, -1 };
    u8 visited[32][32];
    int x, y;

    for (y = 0; y < 32; y++)
    {
        for (x = 0; x < 32; x++)
        {
            outDist[y][x] = 9999;
            visited[y][x] = 0;
            if (x < gBmMapSize.x && y < gBmMapSize.y && targetMask[y][x])
            {
                if (allowTargetOccupied || LegalTerrainStepCost(u, x, y) > 0)
                    outDist[y][x] = 0;
            }
        }
    }

    for (;;)
    {
        int cx = -1, cy = -1, bestD = 9999;
        int d, enterCur;
        for (y = 0; y < gBmMapSize.y; y++)
        {
            for (x = 0; x < gBmMapSize.x; x++)
            {
                if (!visited[y][x] && outDist[y][x] < bestD)
                {
                    bestD = outDist[y][x];
                    cx = x;
                    cy = y;
                }
            }
        }
        if (cx < 0 || bestD >= 9999)
            break;
        visited[cy][cx] = 1;

        enterCur = LegalTerrainStepCost(u, cx, cy);
        if (enterCur < 0)
        {
            if (bestD > 0)
                continue;
            enterCur = 1;
        }
        /* Stepping through a hostile unit isn't legal unless it IS the target itself */
        if (bestD > 0)
        {
            struct Unit * occCur = LegalUnitAt(cx, cy, u);
            if (occCur != NULL && LegalIsHostile(u, occCur))
                continue;
        }

        for (d = 0; d < 4; d++)
        {
            int px = cx + kDx[d];
            int py = cy + kDy[d];
            int nd;

            if (!LegalInBounds(px, py) || visited[py][px])
                continue;
            if (LegalTerrainStepCost(u, px, py) < 0)
                continue;
            nd = bestD + enterCur;
            if (nd < outDist[py][px])
                outDist[py][px] = nd;
        }
    }
}

/* Bump any newly spawned unit that landed on an occupied tile to the nearest open passable tile
 * (mirrors FE8 LoadUnits / GetUnitNearestOpenTile behavior). */
static void LegalBumpOverlappingUnits(void)
{
    int i;
    for (i = FACTION_BLUE + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        int radius, dx, dy, found = 0;
        if (!LegalIsUnitOnMap(u))
            continue;
        if (LegalUnitAt(u->xPos, u->yPos, u) == NULL)
            continue;
        for (radius = 1; radius <= 4 && !found; radius++)
        {
            for (dy = -radius; dy <= radius && !found; dy++)
            {
                for (dx = -radius; dx <= radius && !found; dx++)
                {
                    int nx = u->xPos + dx;
                    int ny = u->yPos + dy;
                    if (LegalAbs(dx) + LegalAbs(dy) != radius)
                        continue;
                    if (LegalTerrainStepCost(u, nx, ny) > 0 && LegalUnitAt(nx, ny, u) == NULL)
                    {
                        u->xPos = (s8)nx;
                        u->yPos = (s8)ny;
                        found = 1;
                    }
                }
            }
        }
    }
}

static u8 LegalChapterBossCharId(u8 ch)
{
    switch (ch)
    {
        case CHAPTER_L_PROLOGUE:    return GRADO_CHAR_BOSS_CH00_RAIDER;
        case CHAPTER_L_2:           return GRADO_CHAR_BOSS_CH02_DRUS;
        case GRADO_CHAPTER_CH05:    return GRADO_CHAR_BOSS_CH05_CORBIN;
        case GRADO_CHAPTER_CH06:    return GRADO_CHAR_BOSS_CH06_SELAS;
        case GRADO_CHAPTER_CH07:    return GRADO_CHAR_BOSS_CH07_DELVIN;
        case GRADO_CHAPTER_CH08:    return GRADO_CHAR_KRAHL;
        case GRADO_CHAPTER_CH11:    return GRADO_CHAR_KRAHL;
        case GRADO_CHAPTER_CH12:    return GRADO_CHAR_BOSS_NEWLYON;
        case GRADO_CHAPTER_CH14:    return GRADO_CHAR_BOSS_CH14_VOSK;
        case GRADO_CHAPTER_CH15:    return GRADO_CHAR_BOSS_CH15_HOLK;
        case GRADO_CHAPTER_CH16:    return GRADO_CHAR_WEISS;
        case GRADO_CHAPTER_CHFINAL: return GRADO_CHAR_BOSS_DREAM;
        default:                    return 0;
    }
}

static int LegalIsBossDead(u8 ch)
{
    u8 bid = LegalChapterBossCharId(ch);
    struct Unit * boss;
    if (bid == 0)
        return 0;
    boss = GetUnitFromCharId(bid);
    return (boss == NULL || (boss->state & US_DEAD) != 0 || boss->curHP <= 0) ? 1 : 0;
}

static int LegalShopWantsAnyItem(u8 ch, const u16 * shopList);

static int LegalFindUnlockedShop(
    u8 ch, const struct ChapterEventGroup * grp,
    int * outX, int * outY, const u16 ** outList)
{
    const EventListScr * ev;
    if (grp == NULL || grp->locationBasedEvents == NULL)
        return 0;
    if (ch == CHAPTER_L_2 && !GradoCh02_IsShopOpen())
        return 0;
    if (ch == GRADO_CHAPTER_CH09 && !GradoCh09_IsShopOpen())
        return 0;
    if (ch == GRADO_CHAPTER_CH15 && !GradoCh15_IsShopOpen())
        return 0;

    ev = grp->locationBasedEvents;
    while ((ev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        if ((ev[0] & 0xFFFFu) == EVT_LIST_CMD_SHOP)
        {
            u32 xy = (u32)ev[2];
            const u16 * slist = (const u16 *)(uintptr_t)ev[1];
            if (LegalShopWantsAnyItem(ch, slist))
            {
                *outX = (int)(xy & 0xFFu);
                *outY = (int)((xy >> 8) & 0xFFu);
                *outList = slist;
                return 1;
            }
        }
        ev += 3;
    }
    return 0;
}

static int LegalRunTurnEvents(
    u8 ch, const struct ChapterEventGroup * grp, int turn, int faction,
    int * outClearedByTurnEvent, struct LegalSimChapterReport * rep)
{
    const EventListScr * ev;
    if (grp == NULL || grp->turnBasedEvents == NULL)
        return 0;

    ev = grp->turnBasedEvents;
    while ((ev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(ev[0] & 0xFFFFu);
        u16 flag = (u16)((ev[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_TURN)
        {
            const EventScr * scr = (const EventScr *)(uintptr_t)ev[1];
            u32 p2 = (u32)ev[2];
            int tStart = (int)(p2 & 0xFFu);
            int tMax   = (int)((p2 >> 8) & 0xFFu);
            int evFac  = (int)((p2 >> 16) & 0xFFu);
            int matchesTurn = (tMax == 0) ? (turn == tStart) : (turn >= tStart && turn <= tMax);

            if (evFac == faction && matchesTurn && (flag == 0 || !CheckFlag(flag)) && scr != NULL)
            {
                struct ExecTrace tr;
                if (ch == CHAPTER_L_2 && turn == 2 && faction == FACTION_BLUE)
                {
                    int m[2] = { 1, 0 }; /* COUNCIL + YES */
                    QueueMenus(m, 2);
                }
                else if (ch == GRADO_CHAPTER_CH10 && turn == 10 && faction == FACTION_BLUE)
                {
                    int m[2] = { 1, 0 }; /* LIMITED + YES */
                    QueueMenus(m, 2);
                }
                else if (ch == GRADO_CHAPTER_CH15 && turn == 2 && faction == FACTION_BLUE)
                {
                    int m[4] = { 1, 0, 1, 0 }; /* LIMITED + YES, JOINT + YES */
                    QueueMenus(m, 4);
                }
                else if (ch == GRADO_CHAPTER_CH18 && turn == 10 && faction == FACTION_BLUE)
                {
                    int m[2] = { 1, 0 }; /* AUTONOMY + YES */
                    QueueMenus(m, 2);
                }

                memset(&tr, 0, sizeof(tr));
                RunEventScr(scr, &tr);
                if (flag != 0)
                    SetFlag(flag);
                rep->turnEventsFired++;
                LegalBumpOverlappingUnits();

                if (ch == GRADO_CHAPTER_CH16
                    && gBmMapTerrain[7][11] == TERRAIN_CLIFF && gBmMapTerrain[7][12] == TERRAIN_CLIFF
                    && gBmMapTerrain[9][11] == TERRAIN_CLIFF && gBmMapTerrain[9][12] == TERRAIN_CLIFF)
                {
                    rep->ch16FissuresOpened = 1;
                }

                if (tr.hitMnc2 > 0 && !CheckFlag(EVFLAG_GAMEOVER))
                {
                    *outClearedByTurnEvent = 1;
                    return 1;
                }
            }
        }
        ev += 3;
    }
    return 0;
}

static int LegalWeaponScoreForPrep(const struct Unit * u, u16 item, int preferRanged)
{
    u16 id = GetItemIndex(item);
    int mt, minR, maxR, sc;
    if (id == 0 || !SimIsAllowedItem(item, 0))
        return -1;
    if (CanUnitUseWeapon((struct Unit *)u, item) != TRUE)
        return -1;
    mt = GetItemMight(item);
    minR = GetItemMinRange(item);
    maxR = GetItemMaxRange(item);
    sc = mt * 10 + GetItemHit(item);
    if (preferRanged && maxR >= 2)
        sc += 300;
    else if (!preferRanged && minR == 1)
        sc += 60;
    return sc;
}

/* Between-chapter FE8 Prep Screen inventory setup: stash overflow into Supply, then equip
 * each deployed unit from Supply BEFORE Turn 1. Once Turn 1 starts, ZERO convoy pulls! */
static void LegalPrepEquipDeployedUnits(u8 ch)
{
    int i, slot, ci;

    /* Put excess items into Supply while keeping Lockpick on Thieves */
    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (u == NULL || u->pCharacterData == NULL || (u->state & (US_DEAD | US_BIT16)))
            continue;
        for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
        {
            u16 it = u->items[slot];
            if (it == 0)
                continue;
            if (!SimIsAllowedItem(it, 0))
            {
                u->items[slot] = 0;
                continue;
            }
            if (SimConvoyAddItem(it, 0))
                u->items[slot] = 0;
        }
        UnitRemoveInvalidItems(u);
    }

    {
        int order[64], nOrd = 0, oi, ch17Elixirs = 0;
        for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
        {
            struct Unit * u0 = GetUnit(i);
            if (SimIsUnitActiveOnMap(u0))
                order[nOrd++] = i;
        }
        if (ch == GRADO_CHAPTER_CHFINAL)
        {
            int a, b;
            for (a = 0; a < nOrd; a++)
                for (b = a + 1; b < nOrd; b++)
                    if (GetUnit(order[b])->pow > GetUnit(order[a])->pow)
                    {
                        int tmp = order[a];
                        order[a] = order[b];
                        order[b] = tmp;
                    }
        }
        for (oi = 0; oi < nOrd; oi++)
        {
            struct Unit * u = GetUnit(order[oi]);
            u8 cid;
            int isHealer, isThief;
        cid = u->pCharacterData->number;
        isHealer = (cid == GRADO_CHAR_NATASHA || cid == GRADO_CHAR_ELNA
                 || cid == GRADO_CHAR_LARACHEL || cid == GRADO_CHAR_SALEH) ? 1 : 0;
        isThief  = ((UNIT_CATTRIBUTES(u) & CA_THIEF) != 0 || u->pClassData->number == CLASS_ROGUE) ? 1 : 0;

        /* 1. Thief: equip Lockpick / Chest Key first; fallback: give Chest Key from Supply to a non-leader if no Thief is alive */
        if (isThief || (ch == GRADO_CHAPTER_CH10 && !isHealer && cid != GRADO_CHAR_AMELIA
                        && GetUnitItemCount(u) < UNIT_ITEM_COUNT))
        {
            for (ci = 0; ci < 200; ci++)
            {
                u16 id = GetItemIndex(sTestConvoyItems[ci]);
                if ((isThief && id == ITEM_LOCKPICK) || id == ITEM_CHESTKEY)
                {
                    if (UnitAddItem(u, sTestConvoyItems[ci]) == TRUE)
                    {
                        sTestConvoyItems[ci] = 0;
                        break;
                    }
                }
            }
        }

        /* 2. Healer: equip up to 2 best usable healing staves (highest uses first!) +
         *    1 usable Restore staff (or a 3rd healing staff on CH-FINAL where no enemy has status staves) */
        if (isHealer)
        {
            static const u16 kHealStaffPref[4] = {
                ITEM_STAFF_PHYSIC, ITEM_STAFF_MEND, ITEM_STAFF_HEAL, ITEM_STAFF_RECOVER
            };
            int k, got = 0, maxHealStaves = (ch == GRADO_CHAPTER_CHFINAL) ? 3 : 2;
            for (k = 0; k < 4 && got < maxHealStaves; k++)
            {
                int bestCi = -1, bestUses = 0;
                for (ci = 0; ci < 200; ci++)
                {
                    if (GetItemIndex(sTestConvoyItems[ci]) == kHealStaffPref[k]
                        && CanUnitUseStaff(u, sTestConvoyItems[ci]) == TRUE
                        && ITEM_USES(sTestConvoyItems[ci]) > bestUses)
                    {
                        bestUses = ITEM_USES(sTestConvoyItems[ci]);
                        bestCi = ci;
                    }
                }
                if (bestCi >= 0 && UnitAddItem(u, sTestConvoyItems[bestCi]) == TRUE)
                {
                    sTestConvoyItems[bestCi] = 0;
                    got++;
                }
            }
            while (got < maxHealStaves)
            {
                int bestCi = -1, bestUses = 0;
                for (ci = 0; ci < 200; ci++)
                {
                    if (SimIsHealStaffId(GetItemIndex(sTestConvoyItems[ci]))
                        && CanUnitUseStaff(u, sTestConvoyItems[ci]) == TRUE
                        && ITEM_USES(sTestConvoyItems[ci]) > bestUses)
                    {
                        bestUses = ITEM_USES(sTestConvoyItems[ci]);
                        bestCi = ci;
                    }
                }
                if (bestCi < 0 || UnitAddItem(u, sTestConvoyItems[bestCi]) != TRUE)
                    break;
                sTestConvoyItems[bestCi] = 0;
                got++;
            }
            if (ch != GRADO_CHAPTER_CHFINAL && GetUnitItemCount(u) < UNIT_ITEM_COUNT)
            {
                for (ci = 0; ci < 200; ci++)
                {
                    if (GetItemIndex(sTestConvoyItems[ci]) == ITEM_STAFF_RESTORE
                        && CanUnitUseStaff(u, sTestConvoyItems[ci]) == TRUE)
                    {
                        if (UnitAddItem(u, sTestConvoyItems[ci]) == TRUE)
                        {
                            sTestConvoyItems[ci] = 0;
                            break;
                        }
                    }
                }
            }
            if (ch == GRADO_CHAPTER_CH17 && GetUnitItemCount(u) < UNIT_ITEM_COUNT)
            {
                for (ci = 0; ci < 200; ci++)
                {
                    if (GetItemIndex(sTestConvoyItems[ci]) == ITEM_VULNERARY)
                    {
                        if (UnitAddItem(u, sTestConvoyItems[ci]) == TRUE)
                        {
                            sTestConvoyItems[ci] = 0;
                            break;
                        }
                    }
                }
            }
        }

        /* 3. Best primary weapon (1-range preferred) + optional 1-2 range (+ 3rd backup on high-density late chapters) */
        {
            int pass, maxPass = (ch >= GRADO_CHAPTER_CH12 && ch != GRADO_CHAPTER_CH17 && ch != GRADO_CHAPTER_CHFINAL
                                 && !isHealer && !isThief && u->pow >= 14) ? 3 : 2;
            for (pass = 0; pass < maxPass; pass++)
            {
                int bestCi = -1, bestSc = -1;
                if (GetUnitItemCount(u) >= ((ch == GRADO_CHAPTER_CHFINAL || maxPass == 3) ? (UNIT_ITEM_COUNT - 1) : UNIT_ITEM_COUNT))
                    break;
                if (isHealer && pass == 1)
                    break;
                if (u->pCharacterData->number == GRADO_CHAR_AMELIA && u->maxHP <= 22 && pass >= 1)
                    break;
                for (ci = 0; ci < 200; ci++)
                {
                    {
                        int wantRanged = (ch == GRADO_CHAPTER_CHFINAL && u->pow >= 18 && u->ranks[ITYPE_AXE] > 0) ? (pass == 0) : (pass == 1);
                        int sc = LegalWeaponScoreForPrep(u, sTestConvoyItems[ci], wantRanged);
                        if (sc >= 0 && ch == GRADO_CHAPTER_CHFINAL)
                        {
                            int uCnt = ITEM_USES(sTestConvoyItems[ci]);
                            sc += (uCnt > 20 ? 20 : uCnt) * 4;
                            if (wantRanged && GetItemMaxRange(sTestConvoyItems[ci]) >= 2)
                                sc += 120;
                            if (u->pClassData->number == CLASS_WYVERN_LORD
                                && GetItemType(sTestConvoyItems[ci]) == ITYPE_LANCE)
                                sc += 60;
                        }
                        if (sc > bestSc)
                        {
                            bestSc = sc;
                            bestCi = ci;
                        }
                    }
                }
                if (bestCi >= 0 && UnitAddItem(u, sTestConvoyItems[bestCi]) == TRUE)
                    sTestConvoyItems[bestCi] = 0;
            }
        }

        /* 4. 1 Elixir (preferred) or Vulnerary if slot free (on CH-FINAL reserve Supply medicine for healers first) */
        if ((ch != GRADO_CHAPTER_CHFINAL || isHealer) && GetUnitItemCount(u) < UNIT_ITEM_COUNT)
        {
            int medPass;
            for (medPass = 0; medPass < 2; medPass++)
            {
                u16 wantMed = (medPass == 0) ? ITEM_ELIXIR : ITEM_VULNERARY;
                int gotMed = 0;
                if (medPass == 0 && ((ch == GRADO_CHAPTER_CH17 && (u->pow < 17 || ch17Elixirs >= 3)) || ch == GRADO_CHAPTER_CH18))
                    continue;
                for (ci = 0; ci < 200; ci++)
                {
                    if (GetItemIndex(sTestConvoyItems[ci]) == wantMed)
                    {
                        if (UnitAddItem(u, sTestConvoyItems[ci]) == TRUE)
                        {
                            sTestConvoyItems[ci] = 0;
                            gotMed = 1;
                            if (wantMed == ITEM_ELIXIR && ch == GRADO_CHAPTER_CH17)
                                ch17Elixirs++;
                            break;
                        }
                    }
                }
                if (gotMed)
                    break;
            }
            /* High-HP frontline tanks (maxHP >= 45) on CH-17 pack a second Elixir from Supply
             * (up to the 2-Elixir CH-17 cap) so they sustain through all 5 Phantom Generals
             * while leaving newly bought CH-16 Vendor Elixirs in Supply for CH-FINAL. */
            if (ch == GRADO_CHAPTER_CH17 && u->maxHP >= 45 && ch17Elixirs < 2 && GetUnitItemCount(u) < UNIT_ITEM_COUNT)
            {
                for (ci = 0; ci < 200; ci++)
                {
                    if (GetItemIndex(sTestConvoyItems[ci]) == ITEM_ELIXIR)
                    {
                        if (UnitAddItem(u, sTestConvoyItems[ci]) == TRUE)
                        {
                            sTestConvoyItems[ci] = 0;
                            ch17Elixirs++;
                            break;
                        }
                    }
                }
            }
        }
        }
        if (ch == GRADO_CHAPTER_CHFINAL)
        {
            for (oi = 0; oi < nOrd; oi++)
            {
                struct Unit * u = GetUnit(order[oi]);
                int medCnt = 0, medPass;
                int wantCnt = (u->pow >= 18) ? 3 : 0;
                for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
                    if (SimIsMedicineItemId(GetItemIndex(u->items[slot])))
                        medCnt++;
                for (medPass = 0; medPass < 2 && medCnt < wantCnt && GetUnitItemCount(u) < UNIT_ITEM_COUNT; medPass++)
                {
                    u16 wantMed = (medPass == 0) ? ITEM_ELIXIR : ITEM_VULNERARY;
                    for (ci = 0; ci < 200 && medCnt < wantCnt && GetUnitItemCount(u) < UNIT_ITEM_COUNT; ci++)
                    {
                        if (GetItemIndex(sTestConvoyItems[ci]) == wantMed)
                        {
                            if (UnitAddItem(u, sTestConvoyItems[ci]) == TRUE)
                            {
                                sTestConvoyItems[ci] = 0;
                                medCnt++;
                            }
                        }
                    }
                }
                /* If 200-slot Supply was full at Prep start, transfer spare Vulneraries from living low-pow roster units */
                if (medCnt < wantCnt && u->pow >= 18 && GetUnitItemCount(u) < UNIT_ITEM_COUNT)
                {
                    int di, ds;
                    for (di = FACTION_BLUE + 1; di < FACTION_GREEN && medCnt < wantCnt && GetUnitItemCount(u) < UNIT_ITEM_COUNT; di++)
                    {
                        struct Unit * donor = GetUnit(di);
                        if (donor == NULL || donor == u || donor->pCharacterData == NULL
                            || (donor->state & (US_DEAD | US_BIT16)) != 0 || donor->pow >= 18)
                            continue;
                        if (donor->pCharacterData->number == GRADO_CHAR_AMELIA)
                            continue;
                        for (ds = 0; ds < UNIT_ITEM_COUNT && medCnt < wantCnt && GetUnitItemCount(u) < UNIT_ITEM_COUNT; ds++)
                        {
                            if (SimIsMedicineItemId(GetItemIndex(donor->items[ds])))
                            {
                                if (UnitAddItem(u, donor->items[ds]) == TRUE)
                                {
                                    donor->items[ds] = 0;
                                    medCnt++;
                                }
                            }
                        }
                        UnitRemoveInvalidItems(donor);
                    }
                }
            }
        }
    }
    (void)ch;
}

static int LegalIsLateHealer(u8 ch, u8 cid);

static int LegalEstimateEnemyThreatAt(
    struct Unit * u, int tx, int ty, const struct Unit * killedFoe);

static int LegalIsAmeliaRescueHandoffTile(const struct Unit * am, int x, int y)
{
    static const int kRx[4] = { 1, -1, 0, 0 };
    static const int kRy[4] = { 0, 0, 1, -1 };
    int ri, rd;

    if (am == NULL || !LegalIsUnitOnMap(am))
        return 0;
    for (ri = FACTION_BLUE + 1; ri < FACTION_GREEN; ri++)
    {
        struct Unit * r = GetUnit(ri);
        if (r == am || !LegalIsUnitOnMap(r) || (r->state & US_UNSELECTABLE) != 0)
            continue;
        if (LegalIsStatusIncapacitated(r) || r->statusIndex == UNIT_STATUS_BERSERK)
            continue;
        if (UNIT_MOV(r) < 6 || CanUnitRescue(r, (struct Unit *)am) != TRUE)
            continue;
        for (rd = 0; rd < 4; rd++)
        {
            int rx = x + kRx[rd], ry = y + kRy[rd];
            int safe = 0;
            if (!LegalInBounds(rx, ry) || LegalTerrainStepCost(r, rx, ry) < 0)
                continue;
            if (LegalUnitAt(rx, ry, r) != NULL)
                continue;
            if (LegalManhattan(r->xPos, r->yPos, rx, ry) > UNIT_MOV(r))
                continue;
            r->state |= US_RESCUING;
            if (LegalEstimateEnemyThreatAt(r, rx, ry, NULL) < r->curHP)
                safe = 1;
            r->state &= ~US_RESCUING;
            if (safe)
                return 1;
        }
    }
    return 0;
}

/* Estimate worst-case enemy damage that could hit `u` at tile `(tx, ty)` on Enemy Phase,
 * excluding `killedFoe` (if this attack kills `killedFoe`). Evaluates EVERY usable weapon
 * slot on each enemy (matching production AiAttemptOffensiveAction) and takes the maximum
 * threat per enemy so secondary ranged weapons (e.g. CH-11 Krahl's Longbow) are never missed! */
static int LegalEstimateEnemyThreatAt(
    struct Unit * u, int tx, int ty, const struct Unit * killedFoe)
{
    int j, totalThreat = 0;
    struct Unit tmpU = *u;
    tmpU.xPos = (s8)tx;
    tmpU.yPos = (s8)ty;

    for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
    {
        struct Unit * foe = GetUnit(j);
        int foeSlot, foeMov, d, maxFoeThreat = 0;

        if (foe == killedFoe || !LegalIsUnitOnMap(foe) || LegalIsStatusIncapacitated(foe))
            continue;
        foeMov = (foe->ai1 == AI_A_03 || (foe->ai_config & AI_UNIT_CONFIG_FLAG_STAY) != 0) ? 0 : UNIT_MOV(foe);
        d = LegalManhattan(foe->xPos, foe->yPos, tx, ty);

        for (foeSlot = 0; foeSlot < UNIT_ITEM_COUNT; foeSlot++)
        {
            u16 foeWpn = foe->items[foeSlot];
            int minR, maxR, evalRange, dmg, hits, slotThreat;
            struct BattleUnit fBu, uBu;

            if (foeWpn == 0 || GetItemIndex(foeWpn) == ITEM_NIGHTMARE)
                continue;
            if (CanUnitUseWeapon(foe, foeWpn) != TRUE)
                continue;
            minR = GetItemMinRange(foeWpn);
            maxR = GetItemMaxRange(foeWpn);
            if (d > foeMov + maxR)
                continue;
            if (foeMov == 0 && (d < minR || d > maxR))
                continue;
            if (d + foeMov < minR)
                continue;
            if (!(UNIT_CATTRIBUTES(foe) & CA_FLYER) && foeMov > 0
                && (gBmMapTerrain[ty][tx] == TERRAIN_WATER || gBmMapTerrain[ty][tx] == TERRAIN_LAKE))
            {
                int ax, ay, hasPassableAtkTile = 0;
                for (ay = ty - maxR; ay <= ty + maxR && !hasPassableAtkTile; ay++)
                {
                    for (ax = tx - maxR; ax <= tx + maxR; ax++)
                    {
                        int ad = LegalManhattan(ax, ay, tx, ty);
                        if (ad < minR || ad > maxR || !LegalInBounds(ax, ay))
                            continue;
                        if (LegalManhattan(foe->xPos, foe->yPos, ax, ay) <= foeMov
                            && LegalTerrainStepCost(foe, ax, ay) > 0)
                        {
                            hasPassableAtkTile = 1;
                            break;
                        }
                    }
                }
                if (!hasPassableAtkTile)
                    continue;
            }

            evalRange = (d >= minR && d <= maxR) ? d : ((d < minR) ? minR : maxR);
            ComputeProductionBattleStats(foe, foeSlot, &tmpU, evalRange, &fBu, &uBu);
            dmg = (fBu.battleAttack > uBu.battleDefense) ? (fBu.battleAttack - uBu.battleDefense) : 0;
            {
                int isVip = (u->pCharacterData->number == GRADO_CHAR_AMELIA
                    || (u->state & US_RESCUING) != 0
                    || LegalIsLateHealer(gPlaySt.chapterIndex, u->pCharacterData->number)) ? 1 : 0;
                if (foe->pClassData->number == CLASS_WYVERN_KNIGHT
                    || foe->pClassData->number == CLASS_WYVERN_KNIGHT_F)
                    dmg = fBu.battleAttack;
                if (dmg <= 0 || fBu.battleEffectiveHitRate <= 0)
                    continue;
                hits = (fBu.battleSpeed >= uBu.battleSpeed + BATTLE_FOLLOWUP_SPEED_THRESHOLD) ? 2 : 1;
                if (fBu.battleEffectiveCritRate > 0 && isVip)
                    slotThreat = dmg * hits * 3;
                else if (fBu.battleEffectiveCritRate >= 6 && gPlaySt.chapterIndex != GRADO_CHAPTER_CHFINAL)
                    slotThreat = dmg * (hits + 2);
                else if (fBu.battleEffectiveCritRate >= 10)
                    slotThreat = dmg * (hits + 1);
                else
                    slotThreat = dmg * hits;
            }
            if (slotThreat > maxFoeThreat)
                maxFoeThreat = slotThreat;
        }
        /* Also include active ballista threat (e.g. CH-07 ballistae at (5,2) and (11,2),
         * range 3..10, Archers/Snipers with CA_BALLISTAE standing on an armed TRAP_BALLISTA)! */
        if ((UNIT_CATTRIBUTES(foe) & CA_BALLISTAE) != 0)
        {
            int blstItem = GetBallistaItemAt(foe->xPos, foe->yPos);
            if (blstItem != 0)
            {
                int bMinR = GetItemMinRange((u16)blstItem);
                int bMaxR = GetItemMaxRange((u16)blstItem);
                if (d >= bMinR && d <= bMaxR)
                {
                    struct BattleUnit fBu, uBu;
                    int dmg, slotThreat;
                    ComputeProductionBattleStats(foe, BU_ISLOT_BALLISTA, &tmpU, d, &fBu, &uBu);
                    dmg = (fBu.battleAttack > uBu.battleDefense) ? (fBu.battleAttack - uBu.battleDefense) : 0;
                    if (dmg > 0 && fBu.battleEffectiveHitRate > 0)
                    {
                        if (fBu.battleEffectiveCritRate > 0
                            && (u->pCharacterData->number == GRADO_CHAR_AMELIA || (u->state & US_RESCUING) != 0))
                            slotThreat = dmg * 3;
                        else if (fBu.battleEffectiveCritRate >= 10)
                            slotThreat = dmg * 2;
                        else
                            slotThreat = dmg;
                        if (slotThreat > maxFoeThreat)
                            maxFoeThreat = slotThreat;
                    }
                }
            }
        }
        totalThreat += maxFoeThreat;
    }
    return totalThreat;
}

static int LegalExecuteCombat(
    struct Unit * attacker, int wpnSlot, struct Unit * defender, int dist,
    struct LegalSimChapterReport * rep)
{
    u16 wpn;
    int minR, maxR;
    struct BattleHit * hit;

    EXPECT(attacker != NULL && defender != NULL);
    EXPECT(wpnSlot >= 0 && wpnSlot < UNIT_ITEM_COUNT);
    EquipUnitItemSlot(attacker, wpnSlot);
    wpn = attacker->items[0];
    EXPECT(CanUnitUseWeapon(attacker, wpn) == TRUE);

    minR = GetItemMinRange(wpn);
    maxR = GetItemMaxRange(wpn);
    if (dist != LegalManhattan(attacker->xPos, attacker->yPos, defender->xPos, defender->yPos)
        || dist < minR || dist > maxR)
    {
        rep->rangeViolations++;
        return 0;
    }

    gActionData.scriptedBattleHits = 0;
    BattleGenerateReal(attacker, defender);

    for (hit = gBattleHitArray; !(hit->info & BATTLE_HIT_INFO_END); hit++)
    {
        if (hit->attributes & BATTLE_HIT_ATTR_HPSTEAL)
            rep->hpDrainHitsObserved++;
    }

    if (gBattleActor.canCounter)
        gBattleActor.unit.items[gBattleActor.weaponSlotIndex] = gBattleActor.weapon;
    if (gBattleTarget.canCounter)
        gBattleTarget.unit.items[gBattleTarget.weaponSlotIndex] = gBattleTarget.weapon;

    UpdateUnitFromBattle(attacker, &gBattleActor);
    UpdateUnitFromBattle(defender, &gBattleTarget);

    if (defender->curHP <= 0)
    {
        if ((defender->state & US_RESCUING) != 0 && defender->rescue != 0)
            UnitDrop(defender, defender->xPos, defender->yPos);
        defender->state |= US_DEAD;
        if (UNIT_FACTION(defender) == FACTION_RED && (defender->state & US_DROP_ITEM) != 0)
        {
            u16 dropItem = (u16)GetUnitLastItem(defender);
            if (dropItem != 0)
                SimConvoyAddItem(dropItem, 0);
        }
    }
    if (attacker->curHP <= 0)
    {
        if ((attacker->state & US_RESCUING) != 0 && attacker->rescue != 0)
            UnitDrop(attacker, attacker->xPos, attacker->yPos);
        attacker->state |= US_DEAD;
        if (UNIT_FACTION(attacker) == FACTION_RED && (attacker->state & US_DROP_ITEM) != 0)
        {
            u16 dropItem = (u16)GetUnitLastItem(attacker);
            if (dropItem != 0)
                SimConvoyAddItem(dropItem, 0);
        }
    }
    return 1;
}

static int LegalExecuteStaffHeal(
    struct Unit * healer, int staffSlot, struct Unit * ally,
    struct LegalSimChapterReport * rep)
{
    u16 staffItem = healer->items[staffSlot];
    u16 staffId = GetItemIndex(staffItem);
    int maxR = (staffId == ITEM_STAFF_PHYSIC) ? GetUnitMagBy2Range(healer) : 1;
    int d = LegalManhattan(healer->xPos, healer->yPos, ally->xPos, ally->yPos);
    int healAmt, sExp;
    struct BattleUnit hBu;

    if (maxR < 1) maxR = 1;
    if (d < 1 || d > maxR)
    {
        rep->rangeViolations++;
        return 0;
    }
    EXPECT(CanUnitUseStaff(healer, staffItem) == TRUE);

    if (staffId == ITEM_STAFF_RESTORE)
    {
        if (ally->statusIndex == UNIT_STATUS_PETRIFY || ally->statusIndex == UNIT_STATUS_13)
            ally->state &= ~(US_UNSELECTABLE | US_HAS_MOVED | US_HAS_MOVED_AI);
        SetUnitStatus(ally, UNIT_STATUS_NONE);
        rep->restoresExecuted++;
    }
    else
    {
        healAmt = GetUnitItemHealAmount(healer, staffItem);
        EXPECT(healAmt > 0);
        AddUnitHp(ally, healAmt);
    }

    memset(&gBattleStats, 0, sizeof(gBattleStats));
    memset(gBattleHitArray, 0, sizeof(gBattleHitArray));
    InitBattleUnit(&hBu, healer);
    hBu.weaponSlotIndex = (u8)staffSlot;
    hBu.weapon = staffItem;
    hBu.weaponBefore = staffItem;
    hBu.weaponAttributes = GetItemAttributes(staffItem);
    hBu.weaponType = GetItemType(staffItem);
    hBu.canCounter = TRUE;
    hBu.wexpMultiplier = 1;

    sExp = GetBattleUnitStaffExp(&hBu);
    hBu.weapon = GetItemAfterUse(hBu.weapon);
    hBu.unit.items[staffSlot] = hBu.weapon;
    hBu.expGain = (s8)sExp;
    if (hBu.unit.exp != UNIT_EXP_DISABLED)
        hBu.unit.exp = (u8)(hBu.unit.exp + sExp);
    CheckBattleUnitLevelUp(&hBu);
    UpdateUnitFromBattle(healer, &hBu);

    rep->healsExecuted++;
    return 1;
}

static int LegalTryOpenChestOnTile(
    struct Unit * u, struct LegalSimChapterReport * rep)
{
    int keySlot, callBefore, slotsBefore, slot;
    struct ExecTrace tr;

    if (gBmMapTerrain[u->yPos][u->xPos] != TERRAIN_CHEST_FULL
        || !IsThereClosedChestAt(u->xPos, u->yPos))
        return 0;

    gActiveUnit = u;
    if (PickCommandUsability(NULL, 0) == MENU_ENABLED)
    {
        /* Rogue Pick: no key consumed */
    }
    else if (ChestCommandUsability(NULL, 0) == MENU_ENABLED)
    {
        keySlot = GetUnitKeyItemSlotForTerrain(u, TERRAIN_CHEST_FULL);
        if (keySlot < 0)
            return 0;
        UnitUpdateUsedItem(u, keySlot);
    }
    else
    {
        return 0;
    }

    slotsBefore = GetUnitItemCount(u);
    callBefore = sCallEventCount;
    memset(&tr, 0, sizeof(tr));
    sDispatchCallEvent = 1;
    sActiveExecTrace = &tr;
    StartAvailableChestTileEvent(u->xPos, u->yPos);
    sDispatchCallEvent = 0;
    sActiveExecTrace = NULL;

    if (sCallEventCount == callBefore)
        return 0;

    for (slot = slotsBefore; slot < UNIT_ITEM_COUNT; slot++)
    {
        u16 it = u->items[slot];
        if (it == 0)
            continue;
        if (!SimIsAllowedItem(it, 0))
            u->items[slot] = 0;
        else if (SimConvoyAddItem(it, 0))
            u->items[slot] = 0;
    }
    UnitRemoveInvalidItems(u);
    rep->chestsOpened++;
    return 1;
}

static u16 LegalPickWantedShopItem(u8 ch, const u16 * shopList)
{
    static const u16 kWantList[13] = {
        ITEM_STAFF_RESTORE,
        ITEM_STAFF_PHYSIC, ITEM_STAFF_MEND, ITEM_STAFF_HEAL,
        ITEM_ELIXIR, ITEM_VULNERARY, ITEM_CHESTKEY,
        ITEM_LANCE_SILVER, ITEM_SWORD_SILVER, ITEM_AXE_SILVER,
        ITEM_LANCE_STEEL, ITEM_SWORD_STEEL, ITEM_AXE_STEEL
    };
    int k;
    for (k = 0; k < 13; k++)
    {
        u16 id = kWantList[k];
        u16 item;
        u32 cost;
        int isSilver = (id == ITEM_LANCE_SILVER || id == ITEM_SWORD_SILVER || id == ITEM_AXE_SILVER) ? 1 : 0;
        if (!ShopContainsItem(shopList, id))
            continue;
        if (id == ITEM_STAFF_RESTORE && LegalPartyHasItemId(ITEM_STAFF_RESTORE))
            continue;
        if (id == ITEM_CHESTKEY && (ch != GRADO_CHAPTER_CH06 || SimConvoyCountItemId(ITEM_CHESTKEY) >= 1))
            continue;
        if (SimIsHealStaffId(id) && SimCountTotalUsesByKind(1) >= 75)
            continue;
        if (id == ITEM_ELIXIR)
        {
            if (ch != GRADO_CHAPTER_CH16 || SimConvoyCountItemId(ITEM_ELIXIR) >= 6)
                continue;
        }
        else if (SimIsMedicineItemId(id) && SimCountTotalUsesByKind(2) >= 24)
            continue;
        if (isSilver && ((ch != GRADO_CHAPTER_CH14
                          && !(ch == GRADO_CHAPTER_CH16 && (id == ITEM_AXE_SILVER || id == ITEM_LANCE_SILVER)))
                         || SimConvoyCountItemId(id) >= ((ch == GRADO_CHAPTER_CH16) ? 1 : 2)))
            continue;
        if (id != ITEM_STAFF_RESTORE && id != ITEM_CHESTKEY && !SimIsHealStaffId(id) && !SimIsMedicineItemId(id) && !isSilver && SimCountTotalUsesByKind(0) >= 240)
            continue;
        item = (u16)MakeNewItem(id);
        cost = (u32)GetItemCost(item);
        if (cost == 0 || gPlaySt.partyGoldAmount < cost)
            continue;
        return id;
    }
    return 0;
}

static int LegalShopWantsAnyItem(u8 ch, const u16 * shopList)
{
    return LegalPickWantedShopItem(ch, shopList) != 0 ? 1 : 0;
}

static int LegalTryShopOnTile(u8 ch, const u16 * shopList)
{
    int bought = 0;
    int maxBuys = (ch == GRADO_CHAPTER_CH16) ? 4 : ((ch == GRADO_CHAPTER_CH06) ? 2 : 1);
    while (bought < maxBuys)
    {
        u16 id = (ch == GRADO_CHAPTER_CH06 && bought > 0)
            ? ((ShopContainsItem(shopList, ITEM_CHESTKEY) && SimConvoyCountItemId(ITEM_CHESTKEY) == 0
                && gPlaySt.partyGoldAmount >= 300u) ? ITEM_CHESTKEY : 0)
            : LegalPickWantedShopItem(ch, shopList);
        u16 item;
        u32 cost;
        if (id == 0)
            break;
        item = (u16)MakeNewItem(id);
        cost = (u32)GetItemCost(item);
        if (!SimConvoyAddItem(item, 0))
            break;
        gPlaySt.partyGoldAmount -= cost;
        bought++;
    }
    return bought > 0 ? 1 : 0;
}

struct LegalBoundHeal {
    int valid;
    struct Unit * healer;
    struct Unit * target;
    int x;
    int y;
    int staffSlot;
};

/* Compute heal HP that an unacted, unreserved deployed ally with a usable Heal/Mend/Physic
 * staff can ACTUALLY legally deliver from a safe reachable tile in THIS SAME Player Phase,
 * excluding `target`, `exclude1`, `exclude2`, and `reservedHealerMask`, avoiding `(blockedX, blockedY)`
 * and `(blockedX2, blockedY2)`, and binding the exact `(healer, target, x, y, staffSlot)`
 * in `*outBoundHeal`! */
static int LegalPickSameTurnHealAt(
    const struct Unit * target, int tx, int ty,
    u64 reservedHealerMask,
    const struct Unit * exclude1, const struct Unit * exclude2,
    int blockedX, int blockedY, int blockedX2, int blockedY2,
    struct LegalBoundHeal * outBoundHeal)
{
    int hi, bestHeal = 0;
    struct LegalBoundHeal bestBh;
    memset(&bestBh, 0, sizeof(bestBh));
    if (outBoundHeal != NULL)
        memset(outBoundHeal, 0, sizeof(*outBoundHeal));
    for (hi = FACTION_BLUE + 1; hi < FACTION_GREEN; hi++)
    {
        struct Unit * h = GetUnit(hi);
        int hBit = hi - (FACTION_BLUE + 1);
        int s, hMove[32][32];
        if (hBit < 0 || hBit >= 62 || (reservedHealerMask & (1ULL << hBit)) != 0)
            continue;
        if (h == target || h == exclude1 || h == exclude2
            || !LegalIsUnitOnMap(h) || (h->state & (US_UNSELECTABLE | US_RESCUING)) != 0)
            continue;
        if (LegalIsStatusIncapacitated(h) || h->statusIndex == UNIT_STATUS_BERSERK)
            continue;
        LegalComputeMoveMapFrom(h, h->xPos, h->yPos, UNIT_MOV(h), hMove);
        for (s = 0; s < UNIT_ITEM_COUNT; s++)
        {
            u16 sid = GetItemIndex(h->items[s]);
            int maxR, x, y, safeX = -1, safeY = -1;
            if (!SimIsHealStaffId(sid) || CanUnitUseStaff(h, h->items[s]) != TRUE)
                continue;
            maxR = (sid == ITEM_STAFF_PHYSIC) ? GetUnitMagBy2Range(h) : 1;
            if (maxR < 1) maxR = 1;
            for (y = 0; y < gBmMapSize.y && safeX < 0; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    int d;
                    struct Unit * occ;
                    if (hMove[y][x] > UNIT_MOV(h))
                        continue;
                    if ((x == tx && y == ty)
                        || (x == blockedX && y == blockedY)
                        || (x == blockedX2 && y == blockedY2))
                        continue;
                    occ = LegalUnitAt(x, y, h);
                    if (occ != NULL
                        && !(occ == target && (tx != target->xPos || ty != target->yPos))
                        && !(exclude1 != NULL && occ == exclude1
                             && (blockedX != exclude1->xPos || blockedY != exclude1->yPos)))
                        continue;
                    d = LegalManhattan(x, y, tx, ty);
                    if (d < 1 || d > maxR)
                        continue;
                    if (LegalEstimateEnemyThreatAt(h, x, y, NULL) < h->curHP)
                    {
                        safeX = x;
                        safeY = y;
                        break;
                    }
                }
            }
            if (safeX >= 0)
            {
                int amt = GetUnitItemHealAmount(h, h->items[s]);
                if (amt > bestHeal)
                {
                    bestHeal = amt;
                    bestBh.valid = 1;
                    bestBh.healer = h;
                    bestBh.target = (struct Unit *)target;
                    bestBh.x = safeX;
                    bestBh.y = safeY;
                    bestBh.staffSlot = s;
                }
            }
        }
    }
    if (bestHeal > 0 && outBoundHeal != NULL)
        *outBoundHeal = bestBh;
    return bestHeal;
}

static int LegalAvailableSameTurnHealAt(
    const struct Unit * target, int tx, int ty, u64 reservedHealerMask,
    struct LegalBoundHeal * outBoundHeal)
{
    return LegalPickSameTurnHealAt(
        target, tx, ty, reservedHealerMask, NULL, NULL, -1, -1, -1, -1, outBoundHeal);
}

static int LegalIsObjectiveCleared(
    u8 ch, const struct ROMChapterData * rom,
    int seized, int escaped, int clearedByTurnEvent)
{
    if (clearedByTurnEvent)
        return 1;
    switch (rom->goalWindowDataType)
    {
        case GOAL_TYPE_DEFEAT_BOSS:
            return LegalIsBossDead(ch);
        case GOAL_TYPE_DEFEAT_ALL:
            if (ch == GRADO_CHAPTER_CH17)
            {
                gEventSlots[EVT_SLOT_C] = 0;
                GradoCh17_AreAllPhantomsDefeated();
                if (gEventSlots[EVT_SLOT_C] != 0)
                    return 1;
            }
            return (CountFactionAlive(FACTION_RED) == 0) ? 1 : 0;
        case GOAL_TYPE_SEIZE:
            return seized;
        case GOAL_TYPE_DEFENSE:
            if (CountFactionAlive(FACTION_RED) == 0)
            {
                if (ch == GRADO_CHAPTER_CH15 && !GradoCh15_HasEnvoyArrivedAtTemple())
                    return 0;
                return 1;
            }
            return 0;
        case GOAL_TYPE_SPECIAL:
            if (ch == CHAPTER_L_4)
                return GradoCh04_IsEvacuationComplete();
            if (ch == GRADO_CHAPTER_CH16)
                return (escaped || CountFactionAlive(FACTION_RED) == 0) ? 1 : 0;
            return 0;
        default:
            return 0;
    }
}

static int LegalHasUpcomingRedTurnEvent(const struct ChapterEventGroup * grp, int turn)
{
    const EventListScr * ev;
    if (grp == NULL || grp->turnBasedEvents == NULL)
        return 0;
    ev = grp->turnBasedEvents;
    while ((ev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        if ((ev[0] & 0xFFFFu) == EVT_LIST_CMD_TURN)
        {
            u32 p2 = (u32)ev[2];
            int tStart = (int)(p2 & 0xFFu);
            int tMax   = (int)((p2 >> 8) & 0xFFu);
            int evFac  = (int)((p2 >> 16) & 0xFFu);
            int lastT  = (tMax == 0) ? tStart : tMax;
            if (evFac == FACTION_RED && lastT >= turn && lastT <= 10)
                return 1;
        }
        ev += 3;
    }
    return 0;
}

/* Intervening-counterattack survival helper used by LegalEvaluateAttackAdmissible:
 * an attacker only avoids the defender's counterattack when hit 1 alone kills (`killsFirstHit`);
 * a 2-hit follow-up kill must survive the defender's intervening counterattack. */
static int LegalIsLateHealer(u8 ch, u8 cid)
{
    if (ch < GRADO_CHAPTER_CH17)
        return 0;
    if (ch == GRADO_CHAPTER_CHFINAL && CountFactionAlive(FACTION_RED) == 1)
        return 0;
    if (cid == GRADO_CHAR_LARACHEL || cid == GRADO_CHAR_NATASHA || cid == GRADO_CHAR_ELNA)
        return 1;
    if (cid == GRADO_CHAR_SALEH && ch >= GRADO_CHAPTER_CH17)
        return 1;
    return 0;
}

static void LegalSimulateCombatVolleys(
    int myHp, int remFoeHp, int foeMaxHp,
    int atkHitDmg, int atkDoubles, int atkBrave, int atkUnbreakable, int atkUses,
    int singleHitConfident,
    int defCanCounter, int defHitDmg, int defDoubles, int defBrave, int defUnbreakable, int defUses,
    int defDrainsHp,
    int * outAtkStrikes, int * outAtkUsed, int * outDefUsed,
    int * outTotalDmg, int * outKillsFirst, int * outKills,
    int * outIncoming, int * outRawCounter, int * outPostFoeHp, int * outNetRemoved)
{
    int atkPerRound = atkBrave ? 2 : 1;
    int atkRawStrikes = (atkDoubles ? 2 : 1) * atkPerRound;
    int atkStrikes = atkUnbreakable
                   ? atkRawStrikes
                   : ((atkUses <= 0) ? 0 : ((atkUses < atkRawStrikes) ? atkUses : atkRawStrikes));
    int v1Strikes = (atkStrikes < atkPerRound) ? atkStrikes : atkPerRound;
    int v2Strikes = atkStrikes - v1Strikes;

    int defPerRound = defBrave ? 2 : 1;
    int defRawStrikes = defCanCounter ? ((defDoubles ? 2 : 1) * defPerRound) : 0;
    int defStrikes = !defCanCounter ? 0
                   : (defUnbreakable
                      ? defRawStrikes
                      : ((defUses <= 0) ? 0 : ((defUses < defRawStrikes) ? defUses : defRawStrikes)));
    int d1Strikes = (defStrikes < defPerRound) ? defStrikes : defPerRound;
    int d2Strikes = defStrikes - d1Strikes;
    int rawCounter = defHitDmg * defStrikes;

    int curMyHp = myHp;
    int curFoeHp = remFoeHp;
    int incoming = 0;
    int drainedTotal = 0;
    int atkUsed = 0, defUsed = 0;
    int i, killsFirst, kills;

    if (foeMaxHp < remFoeHp)
        foeMaxHp = remFoeHp;

    for (i = 0; i < v1Strikes && curFoeHp > 0; i++)
    {
        atkUsed++;
        curFoeHp -= atkHitDmg;
        if (curFoeHp < 0)
            curFoeHp = 0;
    }

    killsFirst = (curFoeHp == 0 && v1Strikes > 0 && (atkStrikes >= 2 || singleHitConfident)) ? 1 : 0;

    if (!killsFirst)
    {
        for (i = 0; i < d1Strikes && curMyHp > 0; i++)
        {
            int dealt = (defHitDmg < curMyHp) ? defHitDmg : curMyHp;
            defUsed++;
            incoming += defHitDmg;
            curMyHp -= dealt;
            if (defDrainsHp && dealt > 0 && curFoeHp > 0)
            {
                int before = curFoeHp;
                curFoeHp += dealt;
                if (curFoeHp > foeMaxHp)
                    curFoeHp = foeMaxHp;
                drainedTotal += (curFoeHp - before);
            }
        }

        if (curFoeHp > 0 && curMyHp > 0 && v2Strikes > 0)
        {
            for (i = 0; i < v2Strikes && curFoeHp > 0; i++)
            {
                atkUsed++;
                curFoeHp -= atkHitDmg;
                if (curFoeHp < 0)
                    curFoeHp = 0;
            }
        }
        else if ((curFoeHp > 0 || !singleHitConfident) && curMyHp > 0 && v2Strikes == 0 && d2Strikes > 0)
        {
            for (i = 0; i < d2Strikes && curMyHp > 0; i++)
            {
                int dealt = (defHitDmg < curMyHp) ? defHitDmg : curMyHp;
                defUsed++;
                incoming += defHitDmg;
                curMyHp -= dealt;
                if (defDrainsHp && dealt > 0 && curFoeHp > 0)
                {
                    int before = curFoeHp;
                    curFoeHp += dealt;
                    if (curFoeHp > foeMaxHp)
                        curFoeHp = foeMaxHp;
                    drainedTotal += (curFoeHp - before);
                }
            }
        }
    }

    kills = (curFoeHp == 0 && atkStrikes > 0 && (atkStrikes >= 2 || singleHitConfident)) ? 1 : 0;

    *outAtkStrikes = atkStrikes;
    *outAtkUsed    = atkUsed;
    *outDefUsed    = defUsed;
    *outTotalDmg   = (atkHitDmg * atkStrikes > drainedTotal) ? (atkHitDmg * atkStrikes - drainedTotal) : 0;
    *outKillsFirst = killsFirst;
    *outKills      = kills;
    *outIncoming   = incoming;
    *outRawCounter = rawCounter;
    *outPostFoeHp  = curFoeHp;
    *outNetRemoved = remFoeHp - curFoeHp;
}

static int LegalSurvivesInterveningCounter(
    const struct Unit * u, u8 ch, const struct BattleUnit * tBu,
    int foeDmg, int simIncoming, int rawCounter, int certainKill,
    int * outIncoming, int * outWorstIncoming)
{
    u8 atkCid = u->pCharacterData->number;
    int isAmelia = (atkCid == GRADO_CHAR_AMELIA) ? 1 : 0;
    int isLateHealer = LegalIsLateHealer(ch, atkCid);
    int incoming = simIncoming;
    int worstIncoming = incoming;

    if ((isAmelia || isLateHealer
         || (atkCid == GRADO_CHAR_CORMAG && (ch == GRADO_CHAPTER_CH08 || ch == GRADO_CHAPTER_CH13)))
        && !certainKill)
    {
        worstIncoming = rawCounter;
        if (tBu->battleEffectiveCritRate > 0 && foeDmg > 0)
            worstIncoming += foeDmg * 2;
    }
    if (outIncoming != NULL)
        *outIncoming = incoming;
    if (outWorstIncoming != NULL)
        *outWorstIncoming = worstIncoming;
    if (u->curHP <= worstIncoming + (isAmelia ? 6 : 2))
        return 0;
    if (isLateHealer && worstIncoming > 0)
        return 0;
    return 1;
}

struct LegalBoundFinisher {
    int valid;
    struct Unit * ally;
    struct Unit * foe;
    int x;
    int y;
    int slot;
    int dist;
};

/* Finisher lookahead check used by LegalEvaluateAttackAdmissible on CH17+:
 * - Strictly requires `remHp > 0` (never short-circuits sub-80%-Hit single-actor attacks).
 * - Skips any ally already bound in `reservedFinisherMask` so two chip attackers never
 *   share one finisher.
 * - Excludes `firstActor`, `reservedHealer`, Lords, rescue carriers, incapacitated/berserked
 *   units, staff-capable allies when any ally needs staff healing/restore, and wounded
 *   medicine-holding allies.
 * - Verifies that finishing `foe` strictly outscores every competing attack target `otherFoe != foe`
 *   available to `ally`, and outputs the bound `struct LegalBoundFinisher` executed immediately next. */
static int LegalCanReadyAllyFinishFoe(
    const struct Unit * firstActor, u8 ch, struct Unit * foe, int remHp, int hitX, int hitY,
    int firstActorWoundedAfter, u64 reservedFinisherMask, u64 reservedHealerMask,
    const struct LegalBoundHeal * firstBoundHeal, int priorHealsClaimed, int firstActorUsedHeal,
    struct LegalBoundFinisher * outPlan);

struct LegalAttackEval {
    struct BattleUnit aBu;
    struct BattleUnit tBu;
    int dmg;
    int totalDmg;
    int incoming;
    int worstIncoming;
    int threat;
    int kills;
    int usedHeal;
    struct LegalBoundHeal boundHeal;
};

static int LegalCanUnitClaimSameTurnHeal(
    const struct Unit * u, u8 ch, const struct Unit * foe, int nextHealsClaimed)
{
    int isAmelia = (u->pCharacterData->number == GRADO_CHAR_AMELIA) ? 1 : 0;
    if (isAmelia)
        return 0;
    if (foe->maxHP >= 60 && CountFactionAlive(FACTION_RED) <= 2 && u->curHP >= 40)
        return 1;
    if (ch >= GRADO_CHAPTER_CH17 && u->maxHP >= 44 && nextHealsClaimed == 0)
        return 1;
    return 0;
}

static int LegalScoreAttackOption(
    u8 ch, const struct Unit * foe, int curFoeHp, const struct LegalAttackEval * ev)
{
    int sc = ev->totalDmg * 12 + ev->aBu.battleEffectiveHitRate * 2
           - ev->incoming * 10 - ev->threat * 4;
    if (ev->kills)
        sc += 700;
    if (curFoeHp < GetUnitMaxHp((struct Unit *)foe))
        sc += 350; /* focus-fire wounded foes! */
    if (foe->pCharacterData->number == LegalChapterBossCharId(ch))
        sc += 250;
    {
        struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        struct Unit * prot = NULL;
        if (am != NULL && LegalIsUnitOnMap(am))
            prot = am;
        else if (am != NULL && (am->state & US_RESCUED) != 0)
        {
            int bi;
            for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
            {
                struct Unit * cu = GetUnit(bi);
                if (LegalIsUnitOnMap(cu) && (cu->state & US_RESCUING) != 0 && cu->rescue == am->index)
                {
                    prot = cu;
                    break;
                }
            }
        }
        if (prot != NULL)
        {
            int dAm = LegalManhattan(foe->xPos, foe->yPos, prot->xPos, prot->yPos);
            if (dAm <= 8)
                sc += (9 - dAm) * ((foe->ai2 != AI_B_03) ? 180 : 120);
        }
    }
    return sc;
}

/* Project a unit's `items[]` after initiating (`isInitiator = 1`, equipping `slot` via
 * `EquipUnitItemSlot`) or defending (`isInitiator = 0`, updating `slot` in place) and
 * expending `strikesUsed` charges via FE8 `GetItemAfterUse` + `UnitRemoveInvalidItems`. */
static void LegalApplyPostCombatInventory(
    struct Unit * u, int isInitiator, int slot, int strikesUsed)
{
    int targetSlot = slot;
    int k;
    if (isInitiator && slot >= 0 && slot < UNIT_ITEM_COUNT && u->items[slot] != 0)
    {
        EquipUnitItemSlot(u, slot);
        targetSlot = 0;
    }
    if (targetSlot >= 0 && targetSlot < UNIT_ITEM_COUNT && strikesUsed > 0
        && u->items[targetSlot] != 0
        && (GetItemAttributes(u->items[targetSlot]) & IA_UNBREAKABLE) == 0)
    {
        for (k = 0; k < strikesUsed && u->items[targetSlot] != 0; k++)
            u->items[targetSlot] = GetItemAfterUse(u->items[targetSlot]);
        UnitRemoveInvalidItems(u);
    }
}

static int LegalEvaluateAttackAdmissible(
    struct Unit * u, u8 ch, struct Unit * foe, int remFoeHp,
    int x, int y, int s, int d, int allowTeamKill,
    u64 reservedFinisherMask, u64 reservedHealerMask,
    const struct Unit * excludeHealer1, const struct Unit * excludeHealer2,
    int blockedX, int blockedY, int blockedX2, int blockedY2,
    int priorHealsClaimed, int extraHealsClaimed,
    struct LegalBoundFinisher * outPlan,
    struct LegalAttackEval * out)
{
    struct Unit tmp = *u;
    u8 atkCid = u->pCharacterData->number;
    int isAmelia = (atkCid == GRADO_CHAR_AMELIA) ? 1 : 0;
    int isLateHealer = LegalIsLateHealer(ch, atkCid);
    u16 atkWpn = u->items[s];
    u32 atkAttr = GetItemAttributes(atkWpn);
    int atkUnbreakable = (atkAttr & IA_UNBREAKABLE) ? 1 : 0;
    int atkBrave = (atkAttr & IA_BRAVE) ? 1 : 0;
    int atkUses = GetItemUses(atkWpn);
    int atkEffect = GetItemWeaponEffect(atkWpn);
    int atkDoubles, singleHitConfident, atkStrikes, atkUsed, defUsed;
    int simIncoming, rawCounter, postFoeHp, netRemoved;
    int defCanCounter, foeDmg, defDoubles, defBrave, defUnbreakable, defUses, defDrainsHp;
    int killsFirst, certainKill, teamKills, postCombatHp, baseAllowed, healAvail, effHp;
    int totalHealsClaimed = priorHealsClaimed + extraHealsClaimed;
    u16 savedUItems[UNIT_ITEM_COUNT];
    u16 savedFoeItems[UNIT_ITEM_COUNT];
    int admissible = 1;

    memset(out, 0, sizeof(*out));
    if (outPlan != NULL)
        memset(outPlan, 0, sizeof(*outPlan));
    if ((u->state & US_RESCUING) != 0 || (!atkUnbreakable && atkUses <= 0))
        return 0;
    tmp.xPos = (s8)x;
    tmp.yPos = (s8)y;
    ComputeProductionBattleStats(&tmp, s, foe, d, &out->aBu, &out->tBu);
    out->dmg = (out->aBu.battleAttack > out->tBu.battleDefense)
             ? (out->aBu.battleAttack - out->tBu.battleDefense) : 0;
    if (out->dmg <= 0 || out->aBu.battleEffectiveHitRate <= 0 || remFoeHp <= 0)
        return 0;

    atkDoubles = (out->aBu.battleSpeed >= out->tBu.battleSpeed + BATTLE_FOLLOWUP_SPEED_THRESHOLD
                  && atkEffect != WPN_EFFECT_HPHALVE
                  && GetItemIndex(atkWpn) != ITEM_MONSTER_STONE) ? 1 : 0;
    singleHitConfident = (out->aBu.battleEffectiveHitRate >= 80
                          || (!isAmelia && ch == GRADO_CHAPTER_CH17
                              && foe->pCharacterData->number == GRADO_CHAR_PHANTOM_VALTER
                              && out->dmg >= remFoeHp
                              && out->aBu.battleEffectiveHitRate >= 65)
                          || (!isAmelia && ch == GRADO_CHAPTER_CHFINAL
                              && CountFactionAlive(FACTION_RED) == 1
                              && foe->pCharacterData->number == GRADO_CHAR_BOSS_DREAM
                              && out->aBu.battleEffectiveHitRate >= 45)) ? 1 : 0;

    defCanCounter = (out->tBu.canCounter && out->tBu.weapon != 0
                     && out->tBu.battleEffectiveHitRate > 0) ? 1 : 0;
    foeDmg = (defCanCounter && out->tBu.battleAttack > out->aBu.battleDefense)
           ? (out->tBu.battleAttack - out->aBu.battleDefense) : 0;
    if (defCanCounter && (foe->pClassData->number == CLASS_WYVERN_KNIGHT
                          || foe->pClassData->number == CLASS_WYVERN_KNIGHT_F))
        foeDmg = out->tBu.battleAttack;
    {
        u16 defWpn = out->tBu.weapon;
        u32 defAttr = defCanCounter ? GetItemAttributes(defWpn) : 0;
        int defEffect = defCanCounter ? GetItemWeaponEffect(defWpn) : 0;
        defUnbreakable = (defAttr & IA_UNBREAKABLE) ? 1 : 0;
        defBrave = (defAttr & IA_BRAVE) ? 1 : 0;
        defUses = defCanCounter ? GetItemUses(defWpn) : 0;
        defDoubles = (defCanCounter
                      && out->tBu.battleSpeed >= out->aBu.battleSpeed + BATTLE_FOLLOWUP_SPEED_THRESHOLD
                      && defEffect != WPN_EFFECT_HPHALVE
                      && GetItemIndex(defWpn) != ITEM_MONSTER_STONE) ? 1 : 0;
        defDrainsHp = (defCanCounter && defEffect == WPN_EFFECT_HPDRAIN) ? 1 : 0;
    }

    LegalSimulateCombatVolleys(
        u->curHP, remFoeHp, GetUnitMaxHp(foe),
        out->dmg, atkDoubles, atkBrave, atkUnbreakable, atkUses,
        singleHitConfident,
        defCanCounter, foeDmg, defDoubles, defBrave, defUnbreakable, defUses, defDrainsHp,
        &atkStrikes, &atkUsed, &defUsed, &out->totalDmg, &killsFirst, &out->kills,
        &simIncoming, &rawCounter, &postFoeHp, &netRemoved);
    if (atkStrikes <= 0)
        return 0;
    certainKill = (killsFirst && out->aBu.battleEffectiveHitRate >= 100) ? 1 : 0;

    if (!LegalSurvivesInterveningCounter(
            u, ch, &out->tBu, foeDmg, simIncoming, rawCounter, certainKill,
            &out->incoming, &out->worstIncoming))
        return 0;

    /* Temporarily project post-combat inventories on both `u` and `foe` (`discussion_r5025637310`)
     * so finisher lookahead (`LegalCanReadyAllyFinishFoe`) and post-combat Enemy Phase threat
     * (`LegalEstimateEnemyThreatAt`) see broken weapons removed and backup weapons equipped! */
    memcpy(savedUItems, u->items, sizeof(savedUItems));
    memcpy(savedFoeItems, foe->items, sizeof(savedFoeItems));
    LegalApplyPostCombatInventory(u, 1, s, atkUsed);
    if (defCanCounter)
        LegalApplyPostCombatInventory(foe, 0, out->tBu.weaponSlotIndex, defUsed);

    postCombatHp = u->curHP - out->worstIncoming;
    teamKills = out->kills;
    if (!teamKills && allowTeamKill && !isAmelia && !isLateHealer && ch >= GRADO_CHAPTER_CH17
        && postFoeHp > 0 && netRemoved > 0 && out->aBu.battleEffectiveHitRate >= 70)
    {
        int threatIfKilled = LegalEstimateEnemyThreatAt(u, x, y, foe);
        int firstNeedsHeal = (postCombatHp <= threatIfKilled) ? 1 : 0;
        struct LegalBoundHeal firstBh;
        int firstSurvivesPlan = 1;
        memset(&firstBh, 0, sizeof(firstBh));
        if (firstNeedsHeal)
        {
            int hAmt = LegalCanUnitClaimSameTurnHeal(u, ch, foe, totalHealsClaimed)
                     ? LegalPickSameTurnHealAt(
                           u, x, y, reservedHealerMask, excludeHealer1, excludeHealer2,
                           blockedX, blockedY, blockedX2, blockedY2, &firstBh)
                     : 0;
            int hEff = postCombatHp + hAmt;
            if (hEff > GetUnitMaxHp(u))
                hEff = GetUnitMaxHp(u);
            if (hAmt <= 0 || !firstBh.valid || hEff <= threatIfKilled)
                firstSurvivesPlan = 0;
        }
        if (firstSurvivesPlan
            && LegalCanReadyAllyFinishFoe(
                u, ch, foe, postFoeHp, x, y,
                (u->curHP - out->incoming < GetUnitMaxHp(u)) ? 1 : 0,
                reservedFinisherMask, reservedHealerMask,
                firstBh.valid ? &firstBh : NULL, totalHealsClaimed, firstNeedsHeal, outPlan))
            teamKills = 1;
    }

    out->threat = LegalEstimateEnemyThreatAt(
        u, x, y,
        ((isAmelia || isLateHealer
          || (atkCid == GRADO_CHAR_CORMAG && ch == GRADO_CHAPTER_CH08))
         ? (certainKill ? foe : NULL) : (teamKills ? foe : NULL)));
    if (isLateHealer && out->threat > 0)
        admissible = 0;

    if (admissible)
    {
        int safeMargin = isAmelia ? 6 : 0;
        struct LegalBoundHeal chosenBh;
        memset(&chosenBh, 0, sizeof(chosenBh));
        baseAllowed = (postCombatHp > out->threat + safeMargin) ? 1 : 0;
        healAvail = 0;
        if (!baseAllowed && LegalCanUnitClaimSameTurnHeal(u, ch, foe, totalHealsClaimed))
        {
            healAvail = LegalPickSameTurnHealAt(
                u, x, y, reservedHealerMask, excludeHealer1, excludeHealer2,
                blockedX, blockedY, blockedX2, blockedY2, &chosenBh);
        }
        effHp = postCombatHp + healAvail;
        if (effHp > GetUnitMaxHp(u))
            effHp = GetUnitMaxHp(u);
        if (effHp <= out->threat + safeMargin)
        {
            admissible = 0;
        }
        else if (!baseAllowed && healAvail > 0 && chosenBh.valid)
        {
            out->usedHeal = 1;
            out->boundHeal = chosenBh;
        }
    }

    if (admissible && !out->kills && defDrainsHp && netRemoved <= 0)
        admissible = 0;

    if (!admissible && outPlan != NULL)
        memset(outPlan, 0, sizeof(*outPlan));

    memcpy(u->items, savedUItems, sizeof(savedUItems));
    memcpy(foe->items, savedFoeItems, sizeof(savedFoeItems));
    return admissible;
}

static int LegalCanReadyAllyFinishFoe(
    const struct Unit * firstActor, u8 ch, struct Unit * foe, int remHp, int hitX, int hitY,
    int firstActorWoundedAfter, u64 reservedFinisherMask, u64 reservedHealerMask,
    const struct LegalBoundHeal * firstBoundHeal, int priorHealsClaimed, int firstActorUsedHeal,
    struct LegalBoundFinisher * outPlan)
{
    int bi;
    int skipBossFinishMed;
    int anyAllyNeedsStaff = firstActorWoundedAfter;
    const struct Unit * reservedHealer = (firstBoundHeal != NULL && firstBoundHeal->valid)
                                       ? firstBoundHeal->healer : NULL;
    int bhX = (firstBoundHeal != NULL && firstBoundHeal->valid) ? firstBoundHeal->x : -1;
    int bhY = (firstBoundHeal != NULL && firstBoundHeal->valid) ? firstBoundHeal->y : -1;
    if (outPlan != NULL)
        memset(outPlan, 0, sizeof(*outPlan));
    if (remHp <= 0)
        return 0;
    if (!anyAllyNeedsStaff)
    {
        for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
        {
            struct Unit * b2 = GetUnit(bi);
            if (LegalIsUnitOnMap(b2) && (b2->curHP < GetUnitMaxHp(b2) || LegalIsStatusRestorable(b2)))
            {
                anyAllyNeedsStaff = 1;
                break;
            }
        }
    }
    skipBossFinishMed = (ch == GRADO_CHAPTER_CHFINAL && CountFactionAlive(FACTION_RED) == 1
                         && foe->pCharacterData->number == GRADO_CHAR_BOSS_DREAM && remHp <= 14) ? 1 : 0;
    for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
    {
        struct Unit * ally = GetUnit(bi);
        int allyBit = bi - (FACTION_BLUE + 1);
        int moveDist[32][32];
        int s, x, y, bestOtherSc = -999999;
        if (allyBit < 0 || allyBit >= 62 || (reservedFinisherMask & (1ULL << allyBit)) != 0)
            continue;
        if (ally == firstActor || ally == reservedHealer || !LegalIsUnitOnMap(ally)
            || (ally->state & (US_UNSELECTABLE | US_RESCUING)) != 0)
            continue;
        if (ally->pCharacterData->number == GRADO_CHAR_AMELIA
            || LegalIsStatusIncapacitated(ally) || ally->statusIndex == UNIT_STATUS_BERSERK)
            continue;
        {
            int ms, holdsMed = 0, hasUsableStaff = 0;
            int medPct = (ch == GRADO_CHAPTER_CHFINAL && CountFactionAlive(FACTION_RED) <= 4) ? 95
                       : ((ch == GRADO_CHAPTER_CH17 && ally->pCharacterData->number == GRADO_CHAR_SALEH) ? 65 : 55);
            for (ms = 0; ms < UNIT_ITEM_COUNT; ms++)
            {
                u16 iid = GetItemIndex(ally->items[ms]);
                if (SimIsMedicineItemId(iid))
                    holdsMed = 1;
                if ((SimIsHealStaffId(iid) || iid == ITEM_STAFF_RESTORE)
                    && CanUnitUseStaff(ally, ally->items[ms]) == TRUE)
                    hasUsableStaff = 1;
            }
            if (hasUsableStaff && anyAllyNeedsStaff)
                continue;
            if (!skipBossFinishMed && holdsMed && ally->curHP * 100 < GetUnitMaxHp(ally) * medPct)
                continue;
            if (!skipBossFinishMed && ch == GRADO_CHAPTER_CHFINAL && CountFactionAlive(FACTION_RED) == 1
                && ally->maxHP >= 45 && ally->curHP * 100 < GetUnitMaxHp(ally) * 95
                && LegalEstimateEnemyThreatAt(ally, ally->xPos, ally->yPos, NULL) > 0)
                continue;
        }
        LegalComputeMoveMapFrom(ally, ally->xPos, ally->yPos, UNIT_MOV(ally), moveDist);

        /* Compute highest competing attack score `bestOtherSc` across all OTHER living Red foes. */
        {
            int oj;
            for (oj = FACTION_RED + 1; oj < FACTION_PURPLE; oj++)
            {
                struct Unit * otherFoe = GetUnit(oj);
                if (otherFoe == foe || !LegalIsUnitOnMap(otherFoe))
                    continue;
                if (ch == GRADO_CHAPTER_CH17 && otherFoe->pCharacterData->number == GRADO_CHAR_RODERICH)
                    continue;
                for (s = 0; s < UNIT_ITEM_COUNT; s++)
                {
                    u16 wpn = ally->items[s];
                    int minR, maxR;
                    if (wpn == 0 || !SimIsAllowedItem(wpn, 0) || CanUnitUseWeapon(ally, wpn) != TRUE)
                        continue;
                    minR = GetItemMinRange(wpn);
                    maxR = GetItemMaxRange(wpn);
                    for (y = otherFoe->yPos - maxR; y <= otherFoe->yPos + maxR; y++)
                    {
                        for (x = otherFoe->xPos - maxR; x <= otherFoe->xPos + maxR; x++)
                        {
                            int d = LegalManhattan(x, y, otherFoe->xPos, otherFoe->yPos);
                            int squareFree;
                            struct LegalAttackEval otherEv;
                            if (d < minR || d > maxR || !LegalInBounds(x, y))
                                continue;
                            squareFree = ((x == ally->xPos && y == ally->yPos)
                                          || ((x == firstActor->xPos && y == firstActor->yPos)
                                              && (hitX != firstActor->xPos || hitY != firstActor->yPos))
                                          || LegalCanStopOn(ally, x, y));
                            if ((x == hitX && y == hitY) || (x == bhX && y == bhY)
                                || moveDist[y][x] > UNIT_MOV(ally) || !squareFree)
                                continue;
                            if (LegalEvaluateAttackAdmissible(
                                    ally, ch, otherFoe, otherFoe->curHP, x, y, s, d, 0,
                                    reservedFinisherMask, reservedHealerMask,
                                    firstActor, reservedHealer, hitX, hitY, bhX, bhY,
                                    priorHealsClaimed, firstActorUsedHeal, NULL, &otherEv))
                            {
                                int osc = LegalScoreAttackOption(ch, otherFoe, otherFoe->curHP, &otherEv);
                                if (osc > bestOtherSc)
                                    bestOtherSc = osc;
                            }
                        }
                    }
                }
            }
        }

        {
            int bestFinSc = bestOtherSc;
            struct LegalBoundFinisher cand;
            memset(&cand, 0, sizeof(cand));
            for (s = 0; s < UNIT_ITEM_COUNT; s++)
            {
                u16 wpn = ally->items[s];
                int minR, maxR;
                if (wpn == 0 || !SimIsAllowedItem(wpn, 0) || CanUnitUseWeapon(ally, wpn) != TRUE)
                    continue;
                minR = GetItemMinRange(wpn);
                maxR = GetItemMaxRange(wpn);
                for (y = foe->yPos - maxR; y <= foe->yPos + maxR; y++)
                {
                    for (x = foe->xPos - maxR; x <= foe->xPos + maxR; x++)
                    {
                        int d = LegalManhattan(x, y, foe->xPos, foe->yPos);
                        int squareFree;
                        struct LegalAttackEval finEval;
                        if (d < minR || d > maxR || !LegalInBounds(x, y))
                            continue;
                        squareFree = ((x == ally->xPos && y == ally->yPos)
                                      || ((x == firstActor->xPos && y == firstActor->yPos)
                                          && (hitX != firstActor->xPos || hitY != firstActor->yPos))
                                      || LegalCanStopOn(ally, x, y));
                        if ((x == hitX && y == hitY) || (x == bhX && y == bhY)
                            || moveDist[y][x] > UNIT_MOV(ally) || !squareFree)
                            continue;
                        if (LegalEvaluateAttackAdmissible(
                                ally, ch, foe, remHp, x, y, s, d, 0,
                                reservedFinisherMask, reservedHealerMask,
                                firstActor, reservedHealer, hitX, hitY, bhX, bhY,
                                priorHealsClaimed, firstActorUsedHeal, NULL, &finEval)
                            && finEval.kills
                            && finEval.aBu.battleEffectiveHitRate >= 70)
                        {
                            int finSc = LegalScoreAttackOption(ch, foe, remHp, &finEval);
                            if (finSc > bestFinSc)
                            {
                                bestFinSc = finSc;
                                cand.valid = 1;
                                cand.ally = ally;
                                cand.foe = foe;
                                cand.x = x;
                                cand.y = y;
                                cand.slot = s;
                                cand.dist = d;
                            }
                        }
                    }
                }
            }
            if (cand.valid)
            {
                if (outPlan != NULL)
                    *outPlan = cand;
                return 1;
            }
        }
    }
    return 0;
}

/* Execute ONE legal action for deployed blue unit `u` on Player Phase.
 * Enforces US_UNSELECTABLE (max 1 action/turn), real Dijkstra movement within UNIT_MOV(u),
 * exact weapon/staff ranges, and Amelia survival safety! */
/* Execute the exact bound `(healer, target, x, y, staffSlot)` selected by `LegalPickSameTurnHealAt`
 * so execution never drifts onto a different healer, target, or non-staff action! */
static int LegalExecuteBoundHeal(
    const struct LegalBoundHeal * bh, struct LegalSimChapterReport * rep)
{
    int hMove[32][32];
    struct Unit * h;
    struct Unit * t;
    u16 staff;
    int maxR, d, oldX, oldY;
    if (bh == NULL || !bh->valid || bh->healer == NULL || bh->target == NULL)
        return 0;
    h = bh->healer;
    t = bh->target;
    if (!LegalIsUnitOnMap(h) || !LegalIsUnitOnMap(t)
        || (h->state & (US_UNSELECTABLE | US_RESCUING)) != 0
        || LegalIsStatusIncapacitated(h) || h->statusIndex == UNIT_STATUS_BERSERK)
        return 0;
    if (t->curHP >= GetUnitMaxHp(t))
        return 1;
    if (bh->staffSlot < 0 || bh->staffSlot >= UNIT_ITEM_COUNT)
        return 0;
    staff = h->items[bh->staffSlot];
    if (!SimIsHealStaffId(GetItemIndex(staff)) || CanUnitUseStaff(h, staff) != TRUE)
        return 0;
    oldX = h->xPos;
    oldY = h->yPos;
    LegalComputeMoveMapFrom(h, oldX, oldY, UNIT_MOV(h), hMove);
    if (!LegalInBounds(bh->x, bh->y) || hMove[bh->y][bh->x] > UNIT_MOV(h)
        || !LegalCanStopOn(h, bh->x, bh->y))
        return 0;
    maxR = (GetItemIndex(staff) == ITEM_STAFF_PHYSIC) ? GetUnitMagBy2Range(h) : 1;
    if (maxR < 1) maxR = 1;
    d = LegalManhattan(bh->x, bh->y, t->xPos, t->yPos);
    if (d < 1 || d > maxR)
        return 0;
    if (LegalEstimateEnemyThreatAt(h, bh->x, bh->y, NULL) >= h->curHP)
        return 0;
    if (!LegalVerifyMoveStep(h, oldX, oldY, bh->x, bh->y, rep))
        return 0;
    h->xPos = (s8)bh->x;
    h->yPos = (s8)bh->y;
    if (!LegalExecuteStaffHeal(h, bh->staffSlot, t, rep))
        return 0;
    h->state |= (US_UNSELECTABLE | US_HAS_MOVED);
    rep->playerPhaseActions++;
    return 1;
}

static int LegalFindFirstAreaBounds(
    const struct ChapterEventGroup * grp, int * outX1, int * outY1, int * outX2, int * outY2)
{
    const EventListScr * mev = (grp != NULL) ? grp->miscBasedEvents : NULL;
    while (mev != NULL && (mev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        if ((mev[0] & 0xFFFFu) == EVT_LIST_CMD_AREA)
        {
            u32 p = (u32)mev[2];
            *outX1 = (int)(p & 0xFFu);
            *outY1 = (int)((p >> 8) & 0xFFu);
            *outX2 = (int)((p >> 16) & 0xFFu);
            *outY2 = (int)((p >> 24) & 0xFFu);
            return 1;
        }
        mev += 3;
    }
    return 0;
}

static int LegalDispatchAreaEventAt(const struct ChapterEventGroup * grp, int x, int y)
{
    const EventListScr * mev = (grp != NULL) ? grp->miscBasedEvents : NULL;
    while (mev != NULL && (mev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        if ((mev[0] & 0xFFFFu) == EVT_LIST_CMD_AREA)
        {
            u32 p = (u32)mev[2];
            int x1 = (int)(p & 0xFFu);
            int y1 = (int)((p >> 8) & 0xFFu);
            int x2 = (int)((p >> 16) & 0xFFu);
            int y2 = (int)((p >> 24) & 0xFFu);
            if (x >= x1 && x <= x2 && y >= y1 && y <= y2)
            {
                const EventScr * ascr = (const EventScr *)(uintptr_t)mev[1];
                struct ExecTrace atr;
                memset(&atr, 0, sizeof(atr));
                RunEventScr(ascr, &atr);
                return 1;
            }
        }
        mev += 3;
    }
    return 0;
}

static int LegalActBlueUnit(
    struct Unit * u, u8 ch, const struct ChapterEventGroup * grp,
    const struct ROMChapterData * rom, int turn,
    const struct LegalBoundFinisher * forcedFinisher,
    int avoidX, int avoidY,
    u64 * ioReservedFinisherMask,
    u64 * ioReservedHealerMask,
    struct LegalBoundFinisher * outBoundFinisher,
    struct LegalBoundHeal * outBoundHeal,
    int * ioSeized, int * ioEscaped, int * ioShopVisits, int * ioHealsClaimed,
    struct LegalSimChapterReport * rep)
{
    int moveDist[32][32];
    int oldX = u->xPos, oldY = u->yPos;
    int isAmelia = (u->pCharacterData->number == GRADO_CHAR_AMELIA) ? 1 : 0;
    int isThief  = ((UNIT_CATTRIBUTES(u) & CA_THIEF) != 0 || u->pClassData->number == CLASS_ROGUE) ? 1 : 0;
    int x, y;
    u64 curHealMask = (ioReservedHealerMask != NULL) ? *ioReservedHealerMask : 0ULL;

    if (outBoundFinisher != NULL)
        memset(outBoundFinisher, 0, sizeof(*outBoundFinisher));
    if (outBoundHeal != NULL)
        memset(outBoundHeal, 0, sizeof(*outBoundHeal));

    if ((u->state & US_UNSELECTABLE) != 0)
    {
        rep->doubleActionViolations++;
        return 0;
    }

    /* Production FE8 playerphase.c: slept, petrified, and berserked units cannot take player actions! */
    if (LegalIsStatusIncapacitated(u) || u->statusIndex == UNIT_STATUS_BERSERK)
        return 0;

    LegalComputeMoveMapFrom(u, oldX, oldY, UNIT_MOV(u), moveDist);

    /* Bound same-turn finisher fast-path: execute a killing finishing attack on
     * `forcedFinisher->foe` before any non-attack branch can preempt `u` (falling back
     * safely to normal evaluation if `firstActor` missed in real 2RN combat)! */
    if (forcedFinisher != NULL && forcedFinisher->valid && LegalIsUnitOnMap(forcedFinisher->foe))
    {
        struct Unit * fFoe = forcedFinisher->foe;
        int bestFx = -1, bestFy = -1, bestFs = -1, bestFd = 0, bestFsc = -999999, bestFheal = 0;
        struct LegalBoundHeal bestFBh;
        int fs;
        u64 fResMask = (ioReservedFinisherMask != NULL) ? *ioReservedFinisherMask : 0ULL;
        memset(&bestFBh, 0, sizeof(bestFBh));
        for (fs = 0; fs < UNIT_ITEM_COUNT; fs++)
        {
            u16 fWpn = u->items[fs];
            int minR, maxR;
            if (fWpn == 0 || !SimIsAllowedItem(fWpn, 0) || CanUnitUseWeapon(u, fWpn) != TRUE)
                continue;
            minR = GetItemMinRange(fWpn);
            maxR = GetItemMaxRange(fWpn);
            for (y = 0; y < gBmMapSize.y; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    int fd, fsc;
                    struct LegalAttackEval fEv;
                    if ((x == avoidX && y == avoidY)
                        || moveDist[y][x] > UNIT_MOV(u) || !LegalCanStopOn(u, x, y))
                        continue;
                    fd = LegalManhattan(x, y, fFoe->xPos, fFoe->yPos);
                    if (fd < minR || fd > maxR)
                        continue;
                    if (!LegalEvaluateAttackAdmissible(
                            u, ch, fFoe, fFoe->curHP, x, y, fs, fd, 0,
                            fResMask, curHealMask,
                            NULL, NULL, avoidX, avoidY, -1, -1, *ioHealsClaimed, 0, NULL, &fEv)
                        || !fEv.kills)
                        continue;
                    fsc = LegalScoreAttackOption(ch, fFoe, fFoe->curHP, &fEv);
                    if (fsc > bestFsc)
                    {
                        bestFsc = fsc;
                        bestFx = x;
                        bestFy = y;
                        bestFs = fs;
                        bestFd = fd;
                        bestFheal = fEv.usedHeal;
                        bestFBh = fEv.boundHeal;
                    }
                }
            }
        }
        if (bestFs >= 0)
        {
            if (!LegalVerifyMoveStep(u, oldX, oldY, bestFx, bestFy, rep))
                return 0;
            u->xPos = (s8)bestFx;
            u->yPos = (s8)bestFy;
            if (!LegalExecuteCombat(u, bestFs, fFoe, bestFd, rep))
                return 0;
            if (bestFheal && bestFBh.valid)
            {
                int hBit = (int)(bestFBh.healer->index - (FACTION_BLUE + 1));
                if (ioReservedHealerMask != NULL && hBit >= 0 && hBit < 62)
                    *ioReservedHealerMask |= (1ULL << hBit);
                if (outBoundHeal != NULL)
                {
                    *outBoundHeal = bestFBh;
                    outBoundHeal->target = u;
                }
                (*ioHealsClaimed)++;
            }
            u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
            rep->playerPhaseActions++;
            return 1;
        }
    }

    /* CH-09 legal Talk to Elna (C-rank Cleric) and RetakeDepot AREA (derived from miscBasedEvents) -> ITEM_STAFF_RESTORE! */
    if (ch == GRADO_CHAPTER_CH09)
    {
        struct Unit * elna = GetUnitFromCharId(GRADO_CHAR_ELNA);
        u16 depotDone = 0;
        if (elna != NULL && LegalIsUnitOnMap(elna) && UNIT_FACTION(elna) == FACTION_GREEN
            && !CheckFlag(EVFLAG_TMP(20)))
        {
            static const int kDx[4] = { 1, -1, 0, 0 };
            static const int kDy[4] = { 0, 0, 1, -1 };
            int d;
            for (d = 0; d < 4; d++)
            {
                int ax = elna->xPos + kDx[d], ay = elna->yPos + kDy[d];
                if (LegalInBounds(ax, ay) && moveDist[ay][ax] <= UNIT_MOV(u) && LegalCanStopOn(u, ax, ay)
                    && LegalEstimateEnemyThreatAt(u, ax, ay, NULL) < u->curHP)
                {
                    if (!LegalVerifyMoveStep(u, oldX, oldY, ax, ay, rep))
                        return 0;
                    u->xPos = (s8)ax;
                    u->yPos = (s8)ay;
                    GradoCh09_RecruitElna();
                    SetFlag(EVFLAG_TMP(20));
                    u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                    rep->playerPhaseActions++;
                    return 1;
                }
            }
        }
        if (GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &depotDone) != GRADO_STATE_VALUE_VALID
            || depotDone == 0)
        {
            int ax1, ay1, ax2, ay2;
            if (LegalFindFirstAreaBounds(grp, &ax1, &ay1, &ax2, &ay2))
            {
                int tx = -1, ty = -1, bestTh = 999999;
                int rx, ry;
                for (ry = ay1; ry <= ay2; ry++)
                {
                    for (rx = ax1; rx <= ax2; rx++)
                    {
                        int th;
                        if (!LegalInBounds(rx, ry) || moveDist[ry][rx] > UNIT_MOV(u) || !LegalCanStopOn(u, rx, ry))
                            continue;
                        th = LegalEstimateEnemyThreatAt(u, rx, ry, NULL);
                        if (th < u->curHP && th < bestTh)
                        {
                            bestTh = th;
                            tx = rx;
                            ty = ry;
                        }
                    }
                }
                if (tx >= 0 && ty >= 0)
                {
                    if (!LegalVerifyMoveStep(u, oldX, oldY, tx, ty, rep))
                        return 0;
                    u->xPos = (s8)tx;
                    u->yPos = (s8)ty;
                    gActiveUnit = u;
                    EXPECT(LegalDispatchAreaEventAt(grp, tx, ty) == 1);
                    u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                    rep->playerPhaseActions++;
                    return 1;
                }
            }
        }
    }

    /* 0. Direct Objective Actions (Seize / Escape / CH-11 & CH-15 Rescue-Escort) */
    if (isAmelia && rom->goalWindowDataType == GOAL_TYPE_SEIZE)
    {
        int sx = rom->destPosX, sy = rom->destPosY;
        int canSeize = (ch != GRADO_CHAPTER_CH11 || GradoCh11_IsGrainDelivered()) ? 1 : 0;
        if (canSeize && LegalInBounds(sx, sy) && moveDist[sy][sx] <= UNIT_MOV(u) && LegalCanStopOn(u, sx, sy))
        {
            if (!LegalVerifyMoveStep(u, oldX, oldY, sx, sy, rep))
                return 0;
            u->xPos = (s8)sx;
            u->yPos = (s8)sy;
            *ioSeized = 1;
            u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
            rep->playerPhaseActions++;
            return 1;
        }
    }

    if (ch == CHAPTER_L_4)
    {
        /* On CH-04, all blue units legally walk west to Escape (0, 3..5); Amelia exits last
         * on turn >= 3 so Turn 2 Warn & Turn 3 BossAggro/R1 fire and real combat occurs! */
        int allowExit = (!isAmelia || (turn >= 3 && GradoCh04_CountRemainingBlueUnits() == 1)) ? 1 : 0;
        if (allowExit)
        {
            for (y = 3; y <= 5; y++)
            {
                if (moveDist[y][0] <= UNIT_MOV(u) && LegalCanStopOn(u, 0, y))
                {
                    if (!LegalVerifyMoveStep(u, oldX, oldY, 0, y, rep))
                        return 0;
                    u->xPos = 0;
                    u->yPos = (s8)y;
                    GradoCh04_ProcessEscapeTileUnit(u);
                    u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                    rep->playerPhaseActions++;
                    return 1;
                }
            }
        }
    }

    if (ch == GRADO_CHAPTER_CH16 && isAmelia && turn >= 4 && rep->ch16FissuresOpened)
    {
        for (y = 6; y <= 10; y++)
        {
            if (moveDist[y][1] <= UNIT_MOV(u) && LegalCanStopOn(u, 1, y))
            {
                if (!LegalVerifyMoveStep(u, oldX, oldY, 1, y, rep))
                    return 0;
                u->xPos = 1;
                u->yPos = (s8)y;
                gActiveUnit = u;
                GradoCh16_CheckWestEscape();
                if (gEventSlots[EVT_SLOT_C] == 2)
                    *ioEscaped = 1;
                u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                rep->playerPhaseActions++;
                return 1;
            }
        }
    }

    /* CH-11 Grain Wagon rescue-escort & CH-15 Rausten Envoy rescue-escort */
    if (ch == GRADO_CHAPTER_CH11 && !GradoCh11_IsGrainDelivered())
    {
        if ((u->state & US_RESCUING) != 0 && u->rescue != 0)
        {
            /* Already carrying wagon: move legally into real delivery zone (23..25, 7..9),
             * avoiding the Seize tile (24,8) so Amelia can step on it! */
            u8 zoneMask[32][32];
            int gDist[32][32];
            int bestX = oldX, bestY = oldY, bestD = 9999;
            memset(zoneMask, 0, sizeof(zoneMask));
            for (y = 7; y <= 9; y++)
                for (x = 23; x <= 25 && x < gBmMapSize.x; x++)
                    if (!(x == 24 && y == 8))
                        zoneMask[y][x] = 1;
            LegalComputeGlobalDistToTargets(u, zoneMask, 0, gDist);
            for (y = 0; y < gBmMapSize.y; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    if (moveDist[y][x] <= UNIT_MOV(u) && LegalCanStopOn(u, x, y)
                        && LegalEstimateEnemyThreatAt(u, x, y, NULL) < u->curHP
                        && gDist[y][x] < bestD)
                    {
                        bestD = gDist[y][x];
                        bestX = x;
                        bestY = y;
                    }
                }
            }
            if (!LegalVerifyMoveStep(u, oldX, oldY, bestX, bestY, rep))
                return 0;
            u->xPos = (s8)bestX;
            u->yPos = (s8)bestY;
            GradoCh11_CheckGrainDelivered();
            u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
            rep->playerPhaseActions++;
            return 1;
        }
        else if (!isAmelia)
        {
            struct Unit * wagon = GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON);
            if (wagon != NULL && LegalIsUnitOnMap(wagon) && CanUnitRescue(u, wagon) == TRUE)
            {
                /* Check if adjacent tile to wagon is legally reachable */
                static const int kDx[4] = { 1, -1, 0, 0 };
                static const int kDy[4] = { 0, 0, 1, -1 };
                int d;
                for (d = 0; d < 4; d++)
                {
                    int ax = wagon->xPos + kDx[d], ay = wagon->yPos + kDy[d];
                    if (LegalInBounds(ax, ay) && moveDist[ay][ax] <= UNIT_MOV(u) && LegalCanStopOn(u, ax, ay))
                    {
                        if (!LegalVerifyMoveStep(u, oldX, oldY, ax, ay, rep))
                            return 0;
                        u->xPos = (s8)ax;
                        u->yPos = (s8)ay;
                        UnitRescue(u, wagon);
                        u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                        rep->playerPhaseActions++;
                        return 1;
                    }
                }
            }
        }
    }

    if (ch == GRADO_CHAPTER_CH15 && !GradoCh15_HasEnvoyArrivedAtTemple())
    {
        if ((u->state & US_RESCUING) != 0 && u->rescue != 0)
        {
            u8 zoneMask[32][32];
            int gDist[32][32];
            int bestX = oldX, bestY = oldY, bestD = 9999;
            memset(zoneMask, 0, sizeof(zoneMask));
            for (y = 6; y <= 8; y++)
                for (x = 20; x <= 22 && x < gBmMapSize.x; x++)
                    zoneMask[y][x] = 1;
            LegalComputeGlobalDistToTargets(u, zoneMask, 0, gDist);
            for (y = 0; y < gBmMapSize.y; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    if (moveDist[y][x] <= UNIT_MOV(u) && LegalCanStopOn(u, x, y)
                        && LegalEstimateEnemyThreatAt(u, x, y, NULL) < u->curHP
                        && gDist[y][x] < bestD)
                    {
                        bestD = gDist[y][x];
                        bestX = x;
                        bestY = y;
                    }
                }
            }
            if (!LegalVerifyMoveStep(u, oldX, oldY, bestX, bestY, rep))
                return 0;
            u->xPos = (s8)bestX;
            u->yPos = (s8)bestY;
            gActiveUnit = u;
            GradoCh15_CheckTempleArrival();
            u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
            rep->playerPhaseActions++;
            return 1;
        }
        else if (!isAmelia)
        {
            struct Unit * envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
            if (envoy != NULL && LegalIsUnitOnMap(envoy) && CanUnitRescue(u, envoy) == TRUE)
            {
                static const int kDx[4] = { 1, -1, 0, 0 };
                static const int kDy[4] = { 0, 0, 1, -1 };
                int d;
                for (d = 0; d < 4; d++)
                {
                    int ax = envoy->xPos + kDx[d], ay = envoy->yPos + kDy[d];
                    if (LegalInBounds(ax, ay) && moveDist[ay][ax] <= UNIT_MOV(u) && LegalCanStopOn(u, ax, ay))
                    {
                        if (!LegalVerifyMoveStep(u, oldX, oldY, ax, ay, rep))
                            return 0;
                        u->xPos = (s8)ax;
                        u->yPos = (s8)ay;
                        UnitRescue(u, envoy);
                        u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                        rep->playerPhaseActions++;
                        return 1;
                    }
                }
            }
        }
    }

    /* Keep any carrier still holding a green escort safely out of enemy range after delivery */
    if ((u->state & US_RESCUING) != 0 && u->rescue != 0)
    {
        struct Unit * carried = GetUnit(u->rescue);
        if (carried != NULL && UNIT_FACTION(carried) == FACTION_GREEN)
        {
            int bestX = oldX, bestY = oldY, minTh = 999999;
            for (y = 0; y < gBmMapSize.y; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    int th;
                    if (moveDist[y][x] > UNIT_MOV(u) || !LegalCanStopOn(u, x, y))
                        continue;
                    th = LegalEstimateEnemyThreatAt(u, x, y, NULL);
                    if (th < minTh)
                    {
                        minTh = th;
                        bestX = x;
                        bestY = y;
                    }
                }
            }
            if (!LegalVerifyMoveStep(u, oldX, oldY, bestX, bestY, rep))
                return 0;
            u->xPos = (s8)bestX;
            u->yPos = (s8)bestY;
            u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
            rep->playerPhaseActions++;
            return 1;
        }
    }

    /* 0b. Authentic FE8 Lord Rescue / Drop:
     *     - If carrying Amelia, keep her safe (threat == 0) and UnitDrop her when enemies are clear
     *       or when a safe drop tile exists on a Seize/Escape chapter.
     *     - If Amelia has already acted this turn and is STILL trapped in lethal Enemy Phase range,
     *       a mounted/flying ally passing real CanUnitRescue(u, amelia) rescues her via UnitRescue! */
    if ((u->state & US_RESCUING) != 0 && u->rescue != 0)
    {
        struct Unit * carried = GetUnit(u->rescue);
        if (carried != NULL && carried->pCharacterData != NULL
            && carried->pCharacterData->number == GRADO_CHAR_AMELIA)
        {
            static const int kDx[4] = { 1, -1, 0, 0 };
            static const int kDy[4] = { 0, 0, 1, -1 };
            int wantDrop = (CountFactionAlive(FACTION_RED) == 0
                || rom->goalWindowDataType == GOAL_TYPE_SEIZE
                || ch == GRADO_CHAPTER_CH16
                || (ch == GRADO_CHAPTER_CHFINAL && CountFactionAlive(FACTION_RED) == 1)) ? 1 : 0;
            int bestX = oldX, bestY = oldY, minTh = 999999, bestCarryDist = -999999, bestDropX = -1, bestDropY = -1;
            int waterDist[32][32];
            int hasWaterRefuge = 0;
            if (ch == GRADO_CHAPTER_CH17 && (UNIT_CATTRIBUTES(u) & CA_FLYER) != 0
                && LegalInBounds(5, 17) && gBmMapTerrain[17][5] == TERRAIN_WATER)
            {
                u8 wMask[32][32];
                memset(wMask, 0, sizeof(wMask));
                wMask[17][5] = 1;
                LegalComputeGlobalDistToTargets(u, wMask, 1, waterDist);
                hasWaterRefuge = 1;
            }

            for (y = 0; y < gBmMapSize.y; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    int th, minEd = 99, minAd = 99, j, bi, carrySc;
                    if (moveDist[y][x] > UNIT_MOV(u) || !LegalCanStopOn(u, x, y))
                        continue;
                    th = LegalEstimateEnemyThreatAt(u, x, y, NULL);
                    for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
                    {
                        struct Unit * foe = GetUnit(j);
                        int ed;
                        if (!LegalIsUnitOnMap(foe))
                            continue;
                        ed = LegalManhattan(x, y, foe->xPos, foe->yPos);
                        if (ed < minEd) minEd = ed;
                    }
                    for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
                    {
                        struct Unit * ally = GetUnit(bi);
                        int ad;
                        if (ally == u || !LegalIsUnitOnMap(ally))
                            continue;
                        ad = LegalManhattan(x, y, ally->xPos, ally->yPos);
                        if (ad < minAd) minAd = ad;
                    }
                    if (minAd == 99) minAd = 0;
                    if (wantDrop && th == 0)
                    {
                        int d;
                        for (d = 0; d < 4; d++)
                        {
                            int dx = x + kDx[d], dy = y + kDy[d];
                            if (LegalTerrainStepCost(carried, dx, dy) > 0
                                && LegalUnitAt(dx, dy, u) == NULL
                                && LegalEstimateEnemyThreatAt(carried, dx, dy, NULL) == 0)
                            {
                                bestX = x; bestY = y;
                                bestDropX = dx; bestDropY = dy;
                                minTh = -1;
                                break;
                            }
                        }
                        if (minTh < 0)
                            break;
                    }
                    if (hasWaterRefuge && waterDist[y][x] < 9999)
                        carrySc = 2000 - waterDist[y][x] * 50;
                    else if (th > 0 || ch == GRADO_CHAPTER_CH17 || ch == GRADO_CHAPTER_CH18 || ch == GRADO_CHAPTER_CHFINAL)
                    {
                        int openSpace = 0, dy, ox;
                        for (dy = -3; dy <= 3; dy++)
                            for (ox = -3; ox <= 3; ox++)
                                if (abs(ox) + abs(dy) <= 3 && LegalTerrainStepCost(u, x + ox, y + dy) > 0)
                                    openSpace++;
                        carrySc = minEd * 14 + openSpace * ((ch == GRADO_CHAPTER_CH17) ? 14 : 2)
                                + ((ch == GRADO_CHAPTER_CH17)
                                   ? (y * 28 - ((x <= 3) ? 160 : 0) - ((x > 12) ? (x - 12) * 80 : 0))
                                   : ((ch == GRADO_CHAPTER_CHFINAL) ? (y * 28) : 0));
                    }
                    else
                        carrySc = minEd * 14 - minAd * 5;
                    if (th < minTh || (th == minTh && carrySc > bestCarryDist))
                    {
                        minTh = th;
                        bestCarryDist = carrySc;
                        bestX = x;
                        bestY = y;
                    }
                }
                if (minTh < 0)
                    break;
            }
            if (!LegalVerifyMoveStep(u, oldX, oldY, bestX, bestY, rep))
                return 0;
            u->xPos = (s8)bestX;
            u->yPos = (s8)bestY;
            if (bestDropX >= 0)
                UnitDrop(u, bestDropX, bestDropY);
            else if (u->curHP < GetUnitMaxHp(u))
            {
                /* Legal FE8 move + Use Vulnerary/Elixir (1 action!) to keep Lord-carrier healthy! */
                int ms;
                for (ms = 0; ms < UNIT_ITEM_COUNT; ms++)
                {
                    if (SimIsMedicineItemId(GetItemIndex(u->items[ms])))
                    {
                        AddUnitHp(u, GetUnitItemHealAmount(u, u->items[ms]));
                        u->items[ms] = GetItemAfterUse(u->items[ms]);
                        UnitRemoveInvalidItems(u);
                        rep->healsExecuted++;
                        break;
                    }
                }
            }
            u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
            rep->playerPhaseActions++;
            return 1;
        }
    }
    else if (!isAmelia && ch != CHAPTER_L_4
             && (UNIT_CATTRIBUTES(u) & CA_MOUNTEDAID) != 0 && UNIT_MOV(u) >= 6)
    {
        struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        int amNeedRescue = 0, amUrgentRescue = 0;
        if (am != NULL && LegalIsUnitOnMap(am)
            && (am->state & US_UNSELECTABLE) != 0
            && !(am->pClassData->attributes & CA_PROMOTED)
            && CanUnitRescue(u, am) == TRUE)
        {
            if (LegalEstimateEnemyThreatAt(am, am->xPos, am->yPos, NULL) >= am->curHP - 2)
            {
                amNeedRescue = 1;
                amUrgentRescue = 1;
            }
            else if (rom->goalWindowDataType != GOAL_TYPE_SEIZE && ch != GRADO_CHAPTER_CH16
                     && am->maxHP <= 36
                     && (((u->pClassData->attributes & CA_PROMOTED) != 0) || u->maxHP >= 25)
                     && ((UNIT_CATTRIBUTES(u) & CA_PEGASUS)
                         || (ch == GRADO_CHAPTER_CHFINAL && u->pow < 18))
                     && UNIT_MOV(u) >= 7
                     && ch >= GRADO_CHAPTER_CH17 && CountFactionAlive(FACTION_RED) > 0)
                amNeedRescue = 1;
        }
        if (amNeedRescue)
        {
            static const int kDx[4] = { 1, -1, 0, 0 };
            static const int kDy[4] = { 0, 0, 1, -1 };
            int d, bestAx = -1, bestAy = -1, bestTh = 999999;
            for (d = 0; d < 4; d++)
            {
                int ax = am->xPos + kDx[d], ay = am->yPos + kDy[d];
                if (LegalInBounds(ax, ay) && moveDist[ay][ax] <= UNIT_MOV(u) && LegalCanStopOn(u, ax, ay))
                {
                    int th;
                    /* Evaluate REAL post-rescue threat with FE8 US_RESCUING Skl/Spd halving active! */
                    u->state |= US_RESCUING;
                    th = LegalEstimateEnemyThreatAt(u, ax, ay, NULL);
                    u->state &= ~US_RESCUING;
                    if (th < bestTh)
                    {
                        bestTh = th;
                        bestAx = ax;
                        bestAy = ay;
                    }
                }
            }
            if (bestAx >= 0 && (amUrgentRescue ? (bestTh < u->curHP) : (bestTh == 0)))
            {
                if (!LegalVerifyMoveStep(u, oldX, oldY, bestAx, bestAy, rep))
                    return 0;
                u->xPos = (s8)bestAx;
                u->yPos = (s8)bestAy;
                UnitRescue(u, am);
                u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                rep->playerPhaseActions++;
                return 1;
            }
        }
    }

    /* 1. Legal Chest Opening (Thief / opener carrying Lockpick or Chest Key reaching a closed chest tile) */
    if ((isThief || (!isAmelia && GetUnitItemSlot(u, ITEM_CHESTKEY) >= 0))
        && (GetUnitKeyItemSlotForTerrain(u, TERRAIN_CHEST_FULL) >= 0 || u->pClassData->number == CLASS_ROGUE))
    {
        u8 chestMask[32][32];
        int hasChest = 0;
        memset(chestMask, 0, sizeof(chestMask));
        for (y = 0; y < gBmMapSize.y; y++)
        {
            for (x = 0; x < gBmMapSize.x; x++)
            {
                if (gBmMapTerrain[y][x] == TERRAIN_CHEST_FULL && IsThereClosedChestAt((s8)x, (s8)y))
                {
                    /* Skip optional Lyon's Box on CH-05 so mandatory MNC2(CH-06) branch executes */
                    if (ch == GRADO_CHAPTER_CH05 && x == 8 && y == 2)
                        continue;
                    /* Skip CH-17 chests (legendary chests are barred by no-legendary rule,
                     * and the 4 charging Phantom Generals punish early east-corridor looting) */
                    if (ch == GRADO_CHAPTER_CH17)
                        continue;
                    chestMask[y][x] = 1;
                    hasChest = 1;
                    if (moveDist[y][x] <= UNIT_MOV(u) && LegalCanStopOn(u, x, y)
                        && LegalEstimateEnemyThreatAt(u, x, y, NULL) == 0)
                    {
                        if (!LegalVerifyMoveStep(u, oldX, oldY, x, y, rep))
                            return 0;
                        u->xPos = (s8)x;
                        u->yPos = (s8)y;
                        LegalTryOpenChestOnTile(u, rep);
                        u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                        rep->playerPhaseActions++;
                        return 1;
                    }
                }
            }
        }
        if (hasChest)
        {
            int gDist[32][32];
            int bestX = oldX, bestY = oldY, bestD = 9999;
            LegalComputeGlobalDistToTargets(u, chestMask, 0, gDist);
            for (y = 0; y < gBmMapSize.y; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    if (moveDist[y][x] <= UNIT_MOV(u) && LegalCanStopOn(u, x, y) && gDist[y][x] < bestD)
                    {
                        if (LegalEstimateEnemyThreatAt(u, x, y, NULL) == 0)
                        {
                            bestD = gDist[y][x];
                            bestX = x;
                            bestY = y;
                        }
                    }
                }
            }
            if (bestD < 9999)
            {
                if (!LegalVerifyMoveStep(u, oldX, oldY, bestX, bestY, rep))
                    return 0;
                u->xPos = (s8)bestX;
                u->yPos = (s8)bestY;
                u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                rep->playerPhaseActions++;
                return 1;
            }
        }
    }

    /* 2. Staff Healing (search ALL usable staves in u->items[0..4] so Physic range 1..Mag/2
     *    is used whenever 1-range Heal/Mend would expose the healer to enemy threat!) */
    {
        struct Unit * bestAlly = NULL;
        int bestStaffSlot = -1, bestX = -1, bestY = -1, bestScore = -999999;
        int s, ai;

        for (s = 0; s < UNIT_ITEM_COUNT; s++)
        {
            u16 sid = GetItemIndex(u->items[s]);
            int maxR;
            if ((!SimIsHealStaffId(sid) && sid != ITEM_STAFF_RESTORE)
                || CanUnitUseStaff(u, u->items[s]) != TRUE)
                continue;
            maxR = (sid == ITEM_STAFF_PHYSIC) ? GetUnitMagBy2Range(u) : 1;
            if (maxR < 1) maxR = 1;

            for (ai = FACTION_BLUE + 1; ai < FACTION_GREEN; ai++)
            {
                struct Unit * ally = GetUnit(ai);
                int needHeal;
                if (ally == u || !LegalIsUnitOnMap(ally))
                    continue;
                needHeal = (sid == ITEM_STAFF_RESTORE)
                    ? LegalIsStatusRestorable(ally)
                    : (ally->curHP < GetUnitMaxHp(ally));
                if (!needHeal)
                    continue;
                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        int d, threat, sc;
                        if (moveDist[y][x] > UNIT_MOV(u) || !LegalCanStopOn(u, x, y))
                            continue;
                        d = LegalManhattan(x, y, ally->xPos, ally->yPos);
                        if (d < 1 || d > maxR)
                            continue;
                        threat = LegalEstimateEnemyThreatAt(u, x, y, NULL);
                        if (threat >= u->curHP || (ch <= GRADO_CHAPTER_CH05 && threat > 0 && u->maxHP <= 22 && ally->pCharacterData->number != GRADO_CHAR_AMELIA))
                            continue;
                        {
                            int isLordOrCarrier = (ally->pCharacterData->number == GRADO_CHAR_AMELIA
                                || (ally->state & US_RESCUING) != 0) ? 1 : 0;
                            int urgentHeal = (isLordOrCarrier
                                || LegalEstimateEnemyThreatAt(ally, ally->xPos, ally->yPos, NULL) >= ally->curHP
                                || (sid == ITEM_STAFF_RESTORE && LegalIsStatusRestorable(ally))) ? 1 : 0;
                            if (threat > 0 && !urgentHeal)
                                continue;
                        }
                        if (sid == ITEM_STAFF_RESTORE)
                        {
                            sc = ((ally->statusIndex == UNIT_STATUS_SLEEP
                                || ally->statusIndex == UNIT_STATUS_SILENCED
                                || ally->statusIndex == UNIT_STATUS_BERSERK
                                || ally->statusIndex == UNIT_STATUS_PETRIFY
                                || ally->statusIndex == UNIT_STATUS_13) ? 950 : 900) - threat * 8;
                        }
                        else
                        {
                            sc = (GetUnitMaxHp(ally) - ally->curHP) * 40 - threat * 8;
                            if (LegalEstimateEnemyThreatAt(ally, ally->xPos, ally->yPos, NULL) >= ally->curHP)
                                sc += 1000; /* urgent: save ally currently in lethal Enemy Phase range! */
                            if (sid != ITEM_STAFF_PHYSIC && threat == 0)
                                sc += 10; /* save Physic charges when 1-range Heal/Mend is equally safe */
                        }
                        if (ally->pCharacterData->number == GRADO_CHAR_AMELIA || (ally->state & US_RESCUING) != 0)
                            sc += 500;
                        if (ch == GRADO_CHAPTER_CHFINAL)
                        {
                            /* Prefer healing from the enemy-away side of the ally so the healer
                             * does not body-block a frontline fighter in 1-tile corridors. */
                            int ej, minEd = 10;
                            for (ej = FACTION_RED + 1; ej < FACTION_PURPLE; ej++)
                            {
                                struct Unit * foe = GetUnit(ej);
                                int ed;
                                if (!LegalIsUnitOnMap(foe))
                                    continue;
                                ed = LegalManhattan(x, y, foe->xPos, foe->yPos);
                                if (ed < minEd)
                                    minEd = ed;
                            }
                            sc += minEd * 3;
                        }
                        if (sc > bestScore)
                        {
                            bestScore = sc;
                            bestAlly = ally;
                            bestStaffSlot = s;
                            bestX = x;
                            bestY = y;
                        }
                    }
                }
            }
        }
        if (bestAlly != NULL && bestStaffSlot >= 0)
        {
            if (!LegalVerifyMoveStep(u, oldX, oldY, bestX, bestY, rep))
                return 0;
            u->xPos = (s8)bestX;
            u->yPos = (s8)bestY;
            LegalExecuteStaffHeal(u, bestStaffSlot, bestAlly, rep);
            u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
            rep->playerPhaseActions++;
            return 1;
        }
    }

    /* 3. Self-Vulnerary/Elixir if wounded below 55% HP (or Amelia below 65% HP),
     *    unless a non-Lord unit can deliver a 1-hit finishing blow to solo BOSS-DREAM! */
    if (u->curHP * 100 < GetUnitMaxHp(u) * ((ch == GRADO_CHAPTER_CHFINAL && CountFactionAlive(FACTION_RED) <= 4) ? 95 : ((ch == GRADO_CHAPTER_CH17 && u->pCharacterData->number == GRADO_CHAR_DUESSEL) ? 80 : ((isAmelia || (ch == GRADO_CHAPTER_CH17 && u->pCharacterData->number == GRADO_CHAR_SALEH)) ? 65 : 55))))
    {
        int skipForBossFinish = 0;
        if (ch == GRADO_CHAPTER_CHFINAL && !isAmelia && CountFactionAlive(FACTION_RED) == 1)
        {
            struct Unit * dr = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
            if (dr != NULL && LegalIsUnitOnMap(dr) && dr->curHP <= 14)
                skipForBossFinish = 1;
        }
        if (skipForBossFinish)
            goto after_self_medicine;
        /* On CH-FINAL when only BOSS-DREAM remains, a wounded tank in BOSS-DREAM's range with
         * a same-turn healer ready holds its tile so BOSS-DREAM cannot regen uncontested! */
        if (ch == GRADO_CHAPTER_CHFINAL && !isAmelia && CountFactionAlive(FACTION_RED) == 1
            && u->maxHP >= 45 && *ioHealsClaimed == 0
            && LegalEstimateEnemyThreatAt(u, oldX, oldY, NULL) > 0)
        {
            struct LegalBoundHeal holdBh;
            int holdHeal = LegalAvailableSameTurnHealAt(u, oldX, oldY, curHealMask, &holdBh);
            int effHp = u->curHP + holdHeal;
            if (effHp > GetUnitMaxHp(u)) effHp = GetUnitMaxHp(u);
            if (holdHeal > 0 && holdBh.valid && effHp > LegalEstimateEnemyThreatAt(u, oldX, oldY, NULL))
            {
                int hBit = (int)(holdBh.healer->index - (FACTION_BLUE + 1));
                if (ioReservedHealerMask != NULL && hBit >= 0 && hBit < 62)
                    *ioReservedHealerMask |= (1ULL << hBit);
                if (outBoundHeal != NULL)
                    *outBoundHeal = holdBh;
                (*ioHealsClaimed)++;
                u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                rep->playerPhaseActions++;
                return 1;
            }
        }
        int ms, bestMedSlot = -1;
        for (ms = 0; ms < UNIT_ITEM_COUNT; ms++)
        {
            u16 mid = GetItemIndex(u->items[ms]);
            if (!SimIsMedicineItemId(mid))
                continue;
            if (bestMedSlot < 0)
                bestMedSlot = ms;
            /* Save full-heal Elixirs for deep wounds (> 16 HP missing) when a Vulnerary is held! */
            if (mid == ITEM_VULNERARY && (GetUnitMaxHp(u) - u->curHP) <= 16)
            {
                bestMedSlot = ms;
                break;
            }
            if (mid == ITEM_ELIXIR && (GetUnitMaxHp(u) - u->curHP) > 16)
            {
                bestMedSlot = ms;
                break;
            }
        }
        if (bestMedSlot >= 0)
        {
            ms = bestMedSlot;
            {
                int safeX = oldX, safeY = oldY, bestTh = LegalEstimateEnemyThreatAt(u, oldX, oldY, NULL);
                int holdBossElixir = (ch == GRADO_CHAPTER_CHFINAL
                    && CountFactionAlive(FACTION_RED) == 1
                    && GetItemIndex(u->items[ms]) == ITEM_ELIXIR
                    && bestTh > 0 && GetUnitMaxHp(u) > bestTh + 6) ? 1 : 0;
                if (!holdBossElixir)
                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        if (moveDist[y][x] <= UNIT_MOV(u) && LegalCanStopOn(u, x, y))
                        {
                            int th = LegalEstimateEnemyThreatAt(u, x, y, NULL);
                            if (th < bestTh)
                            {
                                bestTh = th;
                                safeX = x;
                                safeY = y;
                            }
                        }
                    }
                }
                if (!LegalVerifyMoveStep(u, oldX, oldY, safeX, safeY, rep))
                    return 0;
                u->xPos = (s8)safeX;
                u->yPos = (s8)safeY;
                AddUnitHp(u, GetUnitItemHealAmount(u, u->items[ms]));
                u->items[ms] = GetItemAfterUse(u->items[ms]);
                UnitRemoveInvalidItems(u);
                rep->healsExecuted++;
                u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                rep->playerPhaseActions++;
                return 1;
            }
        }
    }
after_self_medicine:

    /* 4. Legal in-map shop trip for a non-leader/non-vanguard/non-thief unit when supply needs restock!
     *    If the unlocked shop is reachable THIS turn, step onto it and buy 1 item; otherwise if
     *    this unit is our designated shopper (e.g., Franz/Vanessa/Knoll/Neimi) walk toward the shop! */
    if (!isAmelia && !isThief && *ioShopVisits < 3 && gPlaySt.partyGoldAmount >= 800u
        && (SimCountTotalUsesByKind(1) < 60 || SimCountTotalUsesByKind(2) < 18 || SimCountTotalUsesByKind(0) < 200
            || (ch == GRADO_CHAPTER_CH16 && gPlaySt.partyGoldAmount >= 1000u
                && (SimConvoyCountItemId(ITEM_ELIXIR) < 6
                    || SimConvoyCountItemId(ITEM_AXE_SILVER) < 1
                    || SimConvoyCountItemId(ITEM_LANCE_SILVER) < 1))))
    {
        int sx = -1, sy = -1;
        const u16 * slist = NULL;
        u8 cid = u->pCharacterData->number;
        int isShopper = (cid == GRADO_CHAR_FRANZ || cid == GRADO_CHAR_VANESSA
                      || cid == GRADO_CHAR_NEIMI || cid == GRADO_CHAR_KNOLL
                      || cid == GRADO_CHAR_MARISA
                      || (ch == GRADO_CHAPTER_CH16
                          && ((u->ranks[ITYPE_STAFF] > 0 && (UNIT_CATTRIBUTES(u) & CA_MOUNTEDAID) != 0)
                              || cid == GRADO_CHAR_TANA))) ? 1 : 0;
        if (LegalFindUnlockedShop(ch, grp, &sx, &sy, &slist))
        {
            if (moveDist[sy][sx] <= UNIT_MOV(u) && LegalCanStopOn(u, sx, sy)
                && LegalEstimateEnemyThreatAt(u, sx, sy, NULL) < u->curHP)
            {
                if (!LegalVerifyMoveStep(u, oldX, oldY, sx, sy, rep))
                    return 0;
                u->xPos = (s8)sx;
                u->yPos = (s8)sy;
                if (LegalTryShopOnTile(ch, slist))
                    (*ioShopVisits)++;
                u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                rep->playerPhaseActions++;
                return 1;
            }
            else if (isShopper && turn <= 8)
            {
                u8 shopMask[32][32];
                int gDist[32][32];
                int bestX = oldX, bestY = oldY, bestD = 9999;
                memset(shopMask, 0, sizeof(shopMask));
                shopMask[sy][sx] = 1;
                LegalComputeGlobalDistToTargets(u, shopMask, 0, gDist);
                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        if (moveDist[y][x] <= UNIT_MOV(u) && LegalCanStopOn(u, x, y)
                            && gDist[y][x] < bestD
                            && LegalEstimateEnemyThreatAt(u, x, y, NULL) < u->curHP)
                        {
                            bestD = gDist[y][x];
                            bestX = x;
                            bestY = y;
                        }
                    }
                }
                if (bestD < 9999 && (bestX != oldX || bestY != oldY))
                {
                    if (!LegalVerifyMoveStep(u, oldX, oldY, bestX, bestY, rep))
                        return 0;
                    u->xPos = (s8)bestX;
                    u->yPos = (s8)bestY;
                    u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                    rep->playerPhaseActions++;
                    return 1;
                }
            }
        }
    }

    /* 5. Legal Combat Attack (reachable tile + exact equipped weapon [minRange, maxRange]) */
    {
        struct Unit * bestFoe = NULL;
        struct LegalBoundFinisher bestPlan;
        struct LegalBoundHeal bestBh;
        int bestX = -1, bestY = -1, bestSlot = -1, bestDist = 0, bestScore = -999999, bestUsedHeal = 0;
        int j, s;
        u64 curResMask = (ioReservedFinisherMask != NULL) ? *ioReservedFinisherMask : 0ULL;
        memset(&bestPlan, 0, sizeof(bestPlan));
        memset(&bestBh, 0, sizeof(bestBh));

        for (s = 0; s < UNIT_ITEM_COUNT; s++)
        {
            u16 item = u->items[s];
            int minR, maxR;
            if (item == 0 || !SimIsAllowedItem(item, 0) || CanUnitUseWeapon(u, item) != TRUE)
                continue;
            minR = GetItemMinRange(item);
            maxR = GetItemMaxRange(item);

            for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
            {
                struct Unit * foe = GetUnit(j);
                if (!LegalIsUnitOnMap(foe))
                    continue;
                if (ch == GRADO_CHAPTER_CH17 && foe->pCharacterData->number == GRADO_CHAR_RODERICH)
                    continue;

                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        int d, sc;
                        struct LegalAttackEval ev;
                        struct LegalBoundFinisher candPlan;

                        if ((x == avoidX && y == avoidY)
                            || moveDist[y][x] > UNIT_MOV(u) || !LegalCanStopOn(u, x, y))
                            continue;
                        d = LegalManhattan(x, y, foe->xPos, foe->yPos);
                        if (d < minR || d > maxR)
                            continue;

                        if (!LegalEvaluateAttackAdmissible(
                                u, ch, foe, foe->curHP, x, y, s, d,
                                (forcedFinisher != NULL && forcedFinisher->valid) ? 0 : 1,
                                curResMask, curHealMask,
                                NULL, NULL, avoidX, avoidY, -1, -1,
                                *ioHealsClaimed, 0, &candPlan, &ev))
                            continue;
                        if (isThief && (!ev.kills || LegalEstimateEnemyThreatAt(u, x, y, foe) > 0))
                            continue;

                        sc = LegalScoreAttackOption(ch, foe, foe->curHP, &ev);
                        if (sc > bestScore)
                        {
                            bestScore = sc;
                            bestFoe = foe;
                            bestX = x;
                            bestY = y;
                            bestSlot = s;
                            bestDist = d;
                            bestUsedHeal = ev.usedHeal;
                            bestPlan = candPlan;
                            bestBh = ev.boundHeal;
                        }
                    }
                }
            }
        }

        if (bestFoe != NULL)
        {
            if (bestPlan.valid)
            {
                int fBit = (int)(bestPlan.ally->index - (FACTION_BLUE + 1));
                if (ioReservedFinisherMask != NULL && fBit >= 0 && fBit < 62)
                    *ioReservedFinisherMask |= (1ULL << fBit);
                if (outBoundFinisher != NULL)
                    *outBoundFinisher = bestPlan;
            }
            if (!LegalVerifyMoveStep(u, oldX, oldY, bestX, bestY, rep))
                return 0;
            u->xPos = (s8)bestX;
            u->yPos = (s8)bestY;
            if (!LegalExecuteCombat(u, bestSlot, bestFoe, bestDist, rep))
                return 0;
            if (bestUsedHeal && bestBh.valid && LegalIsUnitOnMap(u))
            {
                int hBit = (int)(bestBh.healer->index - (FACTION_BLUE + 1));
                if (ioReservedHealerMask != NULL && hBit >= 0 && hBit < 62)
                    *ioReservedHealerMask |= (1ULL << hBit);
                if (outBoundHeal != NULL)
                {
                    *outBoundHeal = bestBh;
                    outBoundHeal->target = u;
                }
                (*ioHealsClaimed)++;
            }
            u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
            rep->playerPhaseActions++;
            return 1;
        }
    }

    /* 6. Legal Tactical Advance along REAL Dijkstra shortest path toward objective / enemies */
    {
        u8 targetMask[32][32];
        int gDist[32][32];
        int hasTarget = 0, allowOcc = 1;
        int bestX = oldX, bestY = oldY, bestScore = -999999, bestBaitSlot = -1;
        struct LegalBoundHeal bestAdvBh;
        memset(&bestAdvBh, 0, sizeof(bestAdvBh));
        int hasWeapon = (GetUnitEquippedWeaponSlot(u) >= 0) ? 1 : 0;
        u8 advCid = u->pCharacterData->number;
        int isCautiousSupport = (!hasWeapon || isThief || LegalIsLateHealer(ch, advCid)) ? 1 : 0;
        int seizeBlocked = (rom->goalWindowDataType == GOAL_TYPE_SEIZE
            && (LegalUnitAt(rom->destPosX, rom->destPosY, u) != NULL
                || LegalHasUpcomingRedTurnEvent(grp, turn)
                || (ch == GRADO_CHAPTER_CH11 && !GradoCh11_IsGrainDelivered()))) ? 1 : 0;
        int protectLeader = (isAmelia && ch != CHAPTER_L_4 && (ch != GRADO_CHAPTER_CH16 || turn < 4)
                             && !(u->pClassData->attributes & CA_PROMOTED)
                             && (rom->goalWindowDataType != GOAL_TYPE_SEIZE || seizeBlocked)) ? 1 : 0;

        memset(targetMask, 0, sizeof(targetMask));

        if (protectLeader)
        {
            /* Fragile unpromoted Amelia on non-Seize/non-Escape maps stays out of enemy range
             * (threat == 0) while marching right behind allied fighters & healers (never wandering
             * off alone into border reinforcement spawn edges!). */
            for (y = 0; y < gBmMapSize.y; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    int threat, minEnemyD = 99, fighterD = 99, healerD = 99, j, bi, sc;
                    static const int kDx[4] = { 1, -1, 0, 0 };
                    static const int kDy[4] = { 0, 0, 1, -1 };
                    int deg = 0, dd;
                    if (moveDist[y][x] > UNIT_MOV(u) || !LegalCanStopOn(u, x, y))
                        continue;
                    threat = LegalEstimateEnemyThreatAt(u, x, y, NULL);
                    if (threat > 0)
                        continue;
                    for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
                    {
                        struct Unit * foe = GetUnit(j);
                        int ed;
                        if (!LegalIsUnitOnMap(foe))
                            continue;
                        ed = LegalManhattan(x, y, foe->xPos, foe->yPos);
                        if (ed < minEnemyD) minEnemyD = ed;
                    }
                    for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
                    {
                        struct Unit * ally = GetUnit(bi);
                        u8 acid;
                        int ad;
                        if (ally == u || !LegalIsUnitOnMap(ally))
                            continue;
                        acid = ally->pCharacterData->number;
                        ad = LegalManhattan(x, y, ally->xPos, ally->yPos);
                        if (acid == GRADO_CHAR_NATASHA || acid == GRADO_CHAR_ELNA || acid == GRADO_CHAR_LARACHEL)
                        {
                            if (ad < healerD) healerD = ad;
                        }
                        else if (!(UNIT_CATTRIBUTES(ally) & CA_FLYER))
                        {
                            if (ad < fighterD) fighterD = ad;
                        }
                    }
                    for (dd = 0; dd < 4; dd++)
                        if (LegalTerrainStepCost(u, x + kDx[dd], y + kDy[dd]) > 0)
                            deg++;
                    {
                        int waitWave = LegalHasUpcomingRedTurnEvent(grp, turn);
                        int capD = waitWave ? 11 : 8;
                        if (minEnemyD > capD) minEnemyD = capD;
                        if (healerD == 99) healerD = 0;
                        if (fighterD == 99) fighterD = 0;
                        sc = minEnemyD * (waitWave ? 45 : 30)
                           - fighterD * (waitWave ? 0 : 18)
                           - healerD * 16 + deg * 25
                           - ((deg <= 1) ? 200 : 0)
                           - ((x <= 2 || x >= gBmMapSize.x - 3 || y <= 3 || y >= gBmMapSize.y - 2) ? 140 : 0)
                           + ExpansionTerrain_GetAvoid(u->pClassData->pTerrainAvoidLookup, gBmMapTerrain[y][x]);
                    }
                    if (sc > bestScore)
                    {
                        bestScore = sc;
                        bestX = x;
                        bestY = y;
                    }
                }
            }
            hasTarget = 0;
        }
        else if (ch == GRADO_CHAPTER_CHFINAL && (advCid == GRADO_CHAR_SALEH
                 || advCid == GRADO_CHAR_LARACHEL || advCid == GRADO_CHAR_NATASHA || advCid == GRADO_CHAR_ELNA))
        {
            /* On CH-FINAL, healers move toward any wounded frontline fighter (or vanguard Duessel
             * when everyone is full HP) so same-turn boss heals stay in reach! */
            int bi;
            for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
            {
                struct Unit * ally = GetUnit(bi);
                if (ally != u && LegalIsUnitOnMap(ally) && ally->curHP < GetUnitMaxHp(ally))
                {
                    targetMask[ally->yPos][ally->xPos] = 1;
                    hasTarget = 1;
                }
            }
            if (!hasTarget)
            {
                struct Unit * du = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
                if (du != NULL && du != u && LegalIsUnitOnMap(du))
                {
                    struct Unit * dr = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
                    if (dr != NULL && LegalIsUnitOnMap(dr)
                        && ((u->xPos < dr->xPos && du->xPos > dr->xPos)
                            || (u->xPos > dr->xPos && du->xPos < dr->xPos))
                        && u->yPos < dr->yPos + 3)
                    {
                        /* Route south around BOSS-DREAM's 2-range Naglfar threat zone */
                        targetMask[dr->yPos + 3][dr->xPos] = 1;
                    }
                    else
                    {
                        targetMask[du->yPos][du->xPos] = 1;
                    }
                    hasTarget = 1;
                }
            }
        }
        else if (isCautiousSupport)
        {
            /* If carrying a usable Restore staff and an ally has a negative status, walk toward
             * that ally to cast Restore; otherwise stay safely behind deployed allies! */
            int bi, rs, hasRestore = 0;
            for (rs = 0; rs < UNIT_ITEM_COUNT; rs++)
            {
                if (GetItemIndex(u->items[rs]) == ITEM_STAFF_RESTORE
                    && CanUnitUseStaff(u, u->items[rs]) == TRUE)
                {
                    hasRestore = 1;
                    break;
                }
            }
            if (hasRestore)
            {
                for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
                {
                    struct Unit * ally = GetUnit(bi);
                    if (ally != u && LegalIsUnitOnMap(ally) && LegalIsStatusRestorable(ally))
                    {
                        targetMask[ally->yPos][ally->xPos] = 1;
                        hasTarget = 1;
                    }
                }
            }
            if (!hasTarget)
            {
                if (ch == GRADO_CHAPTER_CH17 && CountFactionAlive(FACTION_RED) > 2)
                {
                    /* Stay at maximum safe distance from mobile CH-17 phantoms (Valter/Caellach/Selena)
                     * until the vanguard clears them, rather than marching north into Turn-2 flight range. */
                    int bestSafeSc = -999999;
                    for (y = 0; y < gBmMapSize.y; y++)
                    {
                        for (x = 0; x < gBmMapSize.x; x++)
                        {
                            int th, minEd = 99, j, sc;
                            if (moveDist[y][x] > UNIT_MOV(u) || !LegalCanStopOn(u, x, y))
                                continue;
                            th = LegalEstimateEnemyThreatAt(u, x, y, NULL);
                            if (th > 0)
                                continue;
                            for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
                            {
                                struct Unit * foe = GetUnit(j);
                                if (LegalIsUnitOnMap(foe))
                                {
                                    int ed = LegalManhattan(x, y, foe->xPos, foe->yPos);
                                    if (ed < minEd) minEd = ed;
                                }
                            }
                            sc = minEd * 20;
                            if (x <= 5)
                                sc -= 300; /* avoid dead-end west alcove near Caellach */
                            if (sc > bestSafeSc)
                            {
                                bestSafeSc = sc;
                                bestX = x;
                                bestY = y;
                            }
                        }
                    }
                    if (bestSafeSc > -999999)
                        bestScore = bestSafeSc;
                }
                else
                {
                    for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
                    {
                        struct Unit * ally = GetUnit(bi);
                        if (ally != u && LegalIsUnitOnMap(ally))
                        {
                            targetMask[ally->yPos][ally->xPos] = 1;
                            hasTarget = 1;
                        }
                    }
                }
            }
        }
        else if (ch == GRADO_CHAPTER_CHFINAL && u->curHP < GetUnitMaxHp(u))
        {
            /* Wounded fighter on CH-FINAL moves toward any living healer to top up before engaging BOSS-DREAM! */
            int bi;
            for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
            {
                struct Unit * ally = GetUnit(bi);
                u8 hcid;
                if (ally == u || !LegalIsUnitOnMap(ally))
                    continue;
                hcid = ally->pCharacterData->number;
                if (hcid == GRADO_CHAR_SALEH || hcid == GRADO_CHAR_LARACHEL
                    || hcid == GRADO_CHAR_NATASHA || hcid == GRADO_CHAR_ELNA)
                {
                    targetMask[ally->yPos][ally->xPos] = 1;
                    hasTarget = 1;
                }
            }
        }
        else if (ch == CHAPTER_L_4)
        {
            for (y = 3; y <= 5; y++)
                targetMask[y][0] = 1;
            hasTarget = 1;
            allowOcc = 0;
        }
        else if (ch == GRADO_CHAPTER_CH16 && isAmelia && turn >= 4)
        {
            for (y = 6; y <= 10; y++)
                targetMask[y][1] = 1;
            hasTarget = 1;
            allowOcc = 0;
        }
        else if (isAmelia && rom->goalWindowDataType == GOAL_TYPE_SEIZE
                 && (ch != GRADO_CHAPTER_CH11 || GradoCh11_IsGrainDelivered()))
        {
            if (LegalInBounds(rom->destPosX, rom->destPosY))
            {
                targetMask[rom->destPosY][rom->destPosX] = 1;
                hasTarget = 1;
            }
        }
        else if (rom->goalWindowDataType == GOAL_TYPE_DEFEAT_BOSS || ch == GRADO_CHAPTER_CHFINAL)
        {
            /* Target the boss AND nearby bodyguards (e.g. CH-FINAL Draco Zombie) so vanguard
             * clears bodyguards that would otherwise zone out the boss arena! */
            int j;
            if (ch == GRADO_CHAPTER_CHFINAL)
            {
                for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
                {
                    struct Unit * foe = GetUnit(j);
                    if (LegalIsUnitOnMap(foe) && foe->pCharacterData->number != GRADO_CHAR_BOSS_DREAM)
                    {
                        struct Unit * dr = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
                        int markedSafeRing = 0;
                        if (dr != NULL && LegalIsUnitOnMap(dr)
                            && LegalManhattan(foe->xPos, foe->yPos, dr->xPos, dr->yPos) <= 2)
                        {
                            int hasRange2 = 0, ws;
                            for (ws = 0; ws < UNIT_ITEM_COUNT; ws++)
                            {
                                u16 wpn = u->items[ws];
                                if (wpn != 0 && SimIsAllowedItem(wpn, 0)
                                    && CanUnitUseWeapon(u, wpn) == TRUE
                                    && GetItemMaxRange(wpn) >= 2)
                                {
                                    hasRange2 = 1;
                                    break;
                                }
                            }
                            int rx, ry;
                            for (ry = 0; ry < gBmMapSize.y; ry++)
                            {
                                for (rx = 0; rx < gBmMapSize.x; rx++)
                                {
                                    int fd = LegalManhattan(rx, ry, foe->xPos, foe->yPos);
                                    if (hasRange2
                                        ? (fd == 2 && LegalManhattan(rx, ry, dr->xPos, dr->yPos) > 2)
                                        : (fd == UNIT_MOV(foe) + 2 && LegalManhattan(rx, ry, dr->xPos, dr->yPos) > 4))
                                    {
                                        if (LegalCanStopOn(u, rx, ry))
                                        {
                                            targetMask[ry][rx] = 1;
                                            markedSafeRing = 1;
                                        }
                                    }
                                }
                            }
                        }
                        if (!markedSafeRing)
                            targetMask[foe->yPos][foe->xPos] = 1;
                        hasTarget = 1;
                    }
                }
            }
            if (!hasTarget)
            {
                for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
                {
                    struct Unit * foe = GetUnit(j);
                    if (LegalIsUnitOnMap(foe))
                    {
                        targetMask[foe->yPos][foe->xPos] = 1;
                        hasTarget = 1;
                    }
                }
            }
        }

        if (!hasTarget && !protectLeader && bestScore == -999999)
        {
            int j;
            if (ch == GRADO_CHAPTER_CH17)
            {
                struct Unit * valter = GetUnitFromCharId(GRADO_CHAR_PHANTOM_VALTER);
                if (valter != NULL && LegalIsUnitOnMap(valter) && valter->curHP <= 25)
                {
                    targetMask[valter->yPos][valter->xPos] = 1;
                    hasTarget = 1;
                }
            }
            if (!hasTarget)
            for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
            {
                struct Unit * foe = GetUnit(j);
                if (LegalIsUnitOnMap(foe) && foe->ai2 != AI_B_03)
                {
                    targetMask[foe->yPos][foe->xPos] = 1;
                    hasTarget = 1;
                }
            }
            if (!hasTarget)
            {
                for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
                {
                    struct Unit * foe = GetUnit(j);
                    if (LegalIsUnitOnMap(foe)
                        && !(ch == GRADO_CHAPTER_CH17 && foe->pCharacterData->number == GRADO_CHAR_RODERICH))
                    {
                        targetMask[foe->yPos][foe->xPos] = 1;
                        hasTarget = 1;
                    }
                }
            }
        }

        /* Non-Amelia units must yield the Seize tile and its approach lane to Amelia once cleared! */
        if (!isAmelia && rom->goalWindowDataType == GOAL_TYPE_SEIZE && !hasTarget
            && LegalManhattan(oldX, oldY, rom->destPosX, rom->destPosY) <= 4)
        {
            int curGateDist = LegalManhattan(oldX, oldY, rom->destPosX, rom->destPosY);
            for (y = 0; y < gBmMapSize.y; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    int gd = LegalManhattan(x, y, rom->destPosX, rom->destPosY);
                    if (gd > curGateDist && (x != rom->destPosX || y != rom->destPosY)
                        && moveDist[y][x] <= UNIT_MOV(u) && LegalCanStopOn(u, x, y)
                        && gd > bestScore)
                    {
                        bestX = x;
                        bestY = y;
                        bestScore = gd;
                    }
                }
            }
        }

        /* Check if an unarmed ally is currently occupying a safe (threat==0) tile next to a threatened Lord */
        int yieldSafeTileToLeader = 0;
        if (!hasWeapon && !isAmelia)
        {
            struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
            if (am != NULL && LegalIsUnitOnMap(am)
                && LegalManhattan(oldX, oldY, am->xPos, am->yPos) <= 2
                && LegalEstimateEnemyThreatAt(am, am->xPos, am->yPos, NULL) >= am->curHP
                && LegalEstimateEnemyThreatAt(am, oldX, oldY, NULL) == 0)
                yieldSafeTileToLeader = 1;
        }

        if (hasTarget)
        {
            LegalComputeGlobalDistToTargets(u, targetMask, allowOcc, gDist);
            for (y = 0; y < gBmMapSize.y; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    int threat, sc;
                    if (moveDist[y][x] > UNIT_MOV(u) || !LegalCanStopOn(u, x, y))
                        continue;
                    if (!isAmelia && rom->goalWindowDataType == GOAL_TYPE_SEIZE
                        && x == rom->destPosX && y == rom->destPosY)
                        continue;
                    if (!isAmelia && ch == GRADO_CHAPTER_CH16 && x == 1 && y >= 6 && y <= 10)
                        continue;
                    if (gDist[y][x] >= 9999)
                        continue;
                    threat = LegalEstimateEnemyThreatAt(u, x, y, NULL);
                    if (protectLeader && threat > 0)
                        continue;
                    if (isAmelia && threat > 0 && threat >= u->curHP - 6)
                        continue;
                    if (advCid == GRADO_CHAR_CORMAG && ch == GRADO_CHAPTER_CH08 && threat > 0 && threat >= u->curHP - 16)
                        continue;
                    if (isCautiousSupport && (yieldSafeTileToLeader ? (threat > 0 && threat >= u->curHP - 4)
                        : ((ch == GRADO_CHAPTER_CHFINAL && CountFactionAlive(FACTION_RED) <= 2) ? (threat >= u->curHP) : (threat > 0))))
                        continue;
                    struct LegalBoundHeal candAdvBh;
                    memset(&candAdvBh, 0, sizeof(candAdvBh));
                    if (!isAmelia && threat > 0 && threat >= u->curHP - 6)
                    {
                        int holdHeal = (ch == GRADO_CHAPTER_CHFINAL && CountFactionAlive(FACTION_RED) == 1
                            && u->maxHP >= 45 && *ioHealsClaimed == 0)
                            ? LegalAvailableSameTurnHealAt(u, x, y, curHealMask, &candAdvBh) : 0;
                        int effHp = u->curHP + holdHeal;
                        if (effHp > GetUnitMaxHp(u)) effHp = GetUnitMaxHp(u);
                        if (holdHeal <= 0 || !candAdvBh.valid || effHp <= threat)
                            continue;
                    }
                    /* On CH-16 before Turn 4 Quake, keep Amelia around the east/center side of the fault */
                    if (ch == GRADO_CHAPTER_CH16 && isAmelia && turn < 4 && x < 13)
                        continue;
                    int candBaitSlot = -1;
                    {
                        int canCounterBait = 0;
                        if (ch == GRADO_CHAPTER_CHFINAL
                            && (CountFactionAlive(FACTION_RED) == 1
                                || (CountFactionAlive(FACTION_RED) <= 4 && turn >= 6))
                            && !isAmelia && !isCautiousSupport
                            && u->curHP > threat + 6 && threat > 0)
                        {
                            int ws;
                            for (ws = 0; ws < UNIT_ITEM_COUNT && !canCounterBait; ws++)
                            {
                                u16 wpn = u->items[ws];
                                int minR, maxR, fi;
                                if (wpn == 0 || !SimIsAllowedItem(wpn, 0) || CanUnitUseWeapon(u, wpn) != TRUE)
                                    continue;
                                minR = GetItemMinRange(wpn);
                                maxR = GetItemMaxRange(wpn);
                                for (fi = FACTION_RED + 1; fi < FACTION_PURPLE; fi++)
                                {
                                    struct Unit * of = GetUnit(fi);
                                    int bd, foeMov;
                                    if (!LegalIsUnitOnMap(of))
                                        continue;
                                    foeMov = (of->ai1 == AI_A_03 || (of->ai_config & AI_UNIT_CONFIG_FLAG_STAY) != 0)
                                        ? 0 : UNIT_MOV(of);
                                    bd = LegalManhattan(x, y, of->xPos, of->yPos);
                                    if (foeMov == 0)
                                    {
                                        if (bd >= minR && bd <= maxR)
                                        {
                                            canCounterBait = 1;
                                            candBaitSlot = ws;
                                            break;
                                        }
                                    }
                                    else if (bd <= foeMov + maxR && maxR >= 2)
                                    {
                                        canCounterBait = 1;
                                        candBaitSlot = ws;
                                        break;
                                    }
                                }
                            }
                        }
                        if (canCounterBait)
                            sc = 5000 - threat * 30 - gDist[y][x] * 10;
                        else if (ch == GRADO_CHAPTER_CHFINAL
                                 && CountFactionAlive(FACTION_RED) <= 4 && turn >= 6
                                 && !isAmelia && !isCautiousSupport
                                 && u->maxHP >= 45 && u->curHP > threat + 10)
                            sc = -gDist[y][x] * 45 - threat * 4;
                        else
                            sc = -gDist[y][x] * 20 - threat * 18;
                    }
                    if (yieldSafeTileToLeader && x == oldX && y == oldY)
                        sc -= 500;
                    if (!isAmelia && !(UNIT_CATTRIBUTES(u) & CA_MOUNTEDAID))
                    {
                        struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
                        if (am != NULL && LegalIsUnitOnMap(am)
                            && (am->state & US_UNSELECTABLE) != 0
                            && !(am->pClassData->attributes & CA_PROMOTED)
                            && LegalManhattan(x, y, am->xPos, am->yPos) == 1
                            && LegalEstimateEnemyThreatAt(am, am->xPos, am->yPos, NULL) >= am->curHP - 2)
                            sc -= 5000;
                    }
                    if (!isAmelia)
                    {
                        struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
                        if (am != NULL && LegalIsUnitOnMap(am)
                            && (am->state & US_UNSELECTABLE) == 0
                            && LegalManhattan(x, y, am->xPos, am->yPos) <= UNIT_MOV(am)
                            && LegalEstimateEnemyThreatAt(am, am->xPos, am->yPos, NULL) >= am->curHP
                            && (LegalEstimateEnemyThreatAt(am, x, y, NULL) == 0
                                || LegalIsAmeliaRescueHandoffTile(am, x, y)))
                            continue;
                    }
                    if (sc > bestScore)
                    {
                        bestScore = sc;
                        bestX = x;
                        bestY = y;
                        bestAdvBh = candAdvBh;
                        bestBaitSlot = candBaitSlot;
                    }
                }
            }
        }

        /* Emergency retreat / yield-safe-tile fallback */
        {
            int mustLeaveOld = (LegalEstimateEnemyThreatAt(u, oldX, oldY, NULL) > 0) ? 1 : 0;
            if (!mustLeaveOld && !isAmelia)
            {
                struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
                if (am != NULL && LegalIsUnitOnMap(am) && (am->state & US_UNSELECTABLE) == 0
                    && LegalManhattan(oldX, oldY, am->xPos, am->yPos) <= UNIT_MOV(am)
                    && LegalEstimateEnemyThreatAt(am, am->xPos, am->yPos, NULL) >= am->curHP
                    && LegalEstimateEnemyThreatAt(am, oldX, oldY, NULL) == 0)
                    mustLeaveOld = 1;
            }
            if (bestScore == -999999 && mustLeaveOld)
            {
                int minThreat = 999999, bestRetScore = -999999;
                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        int threat, avo, minEd = 99, j, retSc;
                        if (moveDist[y][x] > UNIT_MOV(u) || !LegalCanStopOn(u, x, y))
                            continue;
                        if (!isAmelia && rom->goalWindowDataType == GOAL_TYPE_SEIZE
                            && x == rom->destPosX && y == rom->destPosY)
                            continue;
                        if (!isAmelia)
                        {
                            struct Unit * am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
                            if (am != NULL && LegalIsUnitOnMap(am)
                                && (am->state & US_UNSELECTABLE) == 0
                                && LegalManhattan(x, y, am->xPos, am->yPos) <= UNIT_MOV(am)
                                && LegalEstimateEnemyThreatAt(am, am->xPos, am->yPos, NULL) >= am->curHP
                                && (LegalEstimateEnemyThreatAt(am, x, y, NULL) == 0
                                    || LegalIsAmeliaRescueHandoffTile(am, x, y)))
                                continue;
                        }
                        threat = LegalEstimateEnemyThreatAt(u, x, y, NULL);
                        for (j = FACTION_RED + 1; j < FACTION_PURPLE; j++)
                        {
                            struct Unit * foe = GetUnit(j);
                            int ed;
                            if (!LegalIsUnitOnMap(foe))
                                continue;
                            ed = LegalManhattan(x, y, foe->xPos, foe->yPos);
                            if (ed < minEd) minEd = ed;
                        }
                        avo = ExpansionTerrain_GetAvoid(u->pClassData->pTerrainAvoidLookup, gBmMapTerrain[y][x]);
                        retSc = minEd * 20 + avo;
                        if (isAmelia && threat >= u->curHP - 2
                            && LegalIsAmeliaRescueHandoffTile(u, x, y))
                            retSc += 100000;
                        if (isAmelia && threat >= u->curHP - 2 && retSc >= 100000)
                        {
                            if (bestRetScore < 100000 || threat < minThreat || (threat == minThreat && retSc > bestRetScore))
                            {
                                minThreat = threat;
                                bestRetScore = retSc;
                                bestX = x;
                                bestY = y;
                                memset(&bestAdvBh, 0, sizeof(bestAdvBh));
                            }
                        }
                        else if (bestRetScore < 100000 && (threat < minThreat || (threat == minThreat && retSc > bestRetScore)))
                        {
                            minThreat = threat;
                            bestRetScore = retSc;
                            bestX = x;
                            bestY = y;
                            memset(&bestAdvBh, 0, sizeof(bestAdvBh));
                        }
                    }
                }
            }
        }

        if (!LegalVerifyMoveStep(u, oldX, oldY, bestX, bestY, rep))
            return 0;
        u->xPos = (s8)bestX;
        u->yPos = (s8)bestY;
        if (bestBaitSlot > 0 && bestBaitSlot < UNIT_ITEM_COUNT && u->items[bestBaitSlot] != 0)
            EquipUnitItemSlot(u, bestBaitSlot);
        if (bestAdvBh.valid)
        {
            int hBit = (int)(bestAdvBh.healer->index - (FACTION_BLUE + 1));
            if (ioReservedHealerMask != NULL && hBit >= 0 && hBit < 62)
                *ioReservedHealerMask |= (1ULL << hBit);
            if (outBoundHeal != NULL)
            {
                *outBoundHeal = bestAdvBh;
                outBoundHeal->target = u;
            }
            (*ioHealsClaimed)++;
        }
        u->state |= (US_UNSELECTABLE | US_HAS_MOVED);
        rep->playerPhaseActions++;
        return 1;
    }
}

/* Production start-of-phase status duration tick matching src/bm.c:104-106
 * (src/bmunit.c::TickActiveFactionTurn + src/bmusailment.c::gProcScr_StatusDecayDisplay).
 * Decrements statusDuration for active units of `faction` and clears statusIndex when
 * duration reaches 0. Runs BEFORE terrain recovery and turn events for each faction. */
static int LegalTickStartOfPhaseStatus(
    int faction, struct LegalSimChapterReport * rep)
{
    int i, expiredCount = 0;

    for (i = faction + 1; i < faction + 0x40; i++)
    {
        struct Unit * unit = GetUnit(i);

        if (!UNIT_IS_VALID(unit))
            continue;
        if (unit->state & (US_DEAD | US_NOT_DEPLOYED | US_RESCUED | US_BIT16))
            continue;
        if (unit->curHP <= 0)
            continue;

        if (unit->barrierDuration != 0)
            unit->barrierDuration--;

        if (unit->statusDuration != 0)
        {
            if (unit->statusIndex != UNIT_STATUS_RECOVER)
                unit->statusDuration--;

            if (unit->statusDuration == 0)
            {
                if (unit->statusIndex == UNIT_STATUS_PETRIFY
                    || unit->statusIndex == UNIT_STATUS_13)
                {
                    unit->state &= ~(US_UNSELECTABLE | US_HAS_MOVED | US_HAS_MOVED_AI);
                }
                SetUnitStatus(unit, UNIT_STATUS_NONE);
                expiredCount++;
                if (rep != NULL)
                    rep->statusExpirations++;
            }
        }
        else if (unit->statusIndex != UNIT_STATUS_NONE
                 && unit->statusIndex != UNIT_STATUS_RECOVER)
        {
            SetUnitStatus(unit, UNIT_STATUS_NONE);
            expiredCount++;
            if (rep != NULL)
                rep->statusExpirations++;
        }
    }
    return expiredCount;
}

/* Production start-of-phase terrain recovery matching src/bm.c:104-110
 * (gProcScr_TerrainHealDisplay -> src/bmtarget.c::MakeTerrainHealTargetList ->
 * src/bmusailment.c::ApplyHazardHealing) using REAL linked TerrainTable_HealAmount[]
 * and TerrainTable_HealsStatus[]. Runs BEFORE phase turn events for each faction. */
static int LegalApplyStartOfPhaseTerrainRecovery(
    int faction, struct LegalSimChapterReport * rep)
{
    int i, totalHealed = 0;

    for (i = faction + 1; i < faction + 0x40; i++)
    {
        struct Unit * unit = GetUnit(i);
        int terrainId, healPct, amount, maxHp, beforeHp;

        if (!UNIT_IS_VALID(unit))
            continue;
        if (unit->state & (US_DEAD | US_NOT_DEPLOYED | US_RESCUED | US_BIT16))
            continue;
        if (unit->curHP <= 0 || !LegalInBounds(unit->xPos, unit->yPos))
            continue;

        terrainId = gBmMapTerrain[unit->yPos][unit->xPos];
        if (terrainId < 0 || terrainId >= EXPANSION_TERRAIN_MAX)
            continue;

        healPct = GetTerrainHealAmount(terrainId);
        maxHp = GetUnitMaxHp(unit);
        beforeHp = GetUnitCurrentHp(unit);
        if (healPct != 0 && beforeHp != maxHp)
        {
            amount = (healPct * maxHp) / 100;
            if (amount > 0)
            {
                int gained;
                AddUnitHp(unit, amount);
                gained = GetUnitCurrentHp(unit) - beforeHp;
                if (gained > 0)
                {
                    totalHealed += gained;
                    if (rep != NULL)
                    {
                        rep->terrainHealsApplied++;
                        rep->terrainHpRestored += gained;
                    }
                }
            }
        }

        if (GetTerrainHealsStatus(terrainId) != 0 && unit->statusIndex != UNIT_STATUS_NONE)
        {
            if (unit->statusIndex == UNIT_STATUS_13)
                unit->statusIndex = UNIT_STATUS_PETRIFY;
            SetUnitStatus(unit, UNIT_STATUS_NONE);
        }
    }
    return totalHealed;
}

static const char * LegalCheckRequiredLossConditions(u8 ch)
{
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);

    if (amelia == NULL || (amelia->state & US_DEAD) != 0 || amelia->curHP <= 0)
        return (gPlaySt.faction == FACTION_RED) ? "amelia_died_enemy_phase" : "amelia_died_player_phase";
    if (ch == GRADO_CHAPTER_CH11)
    {
        GradoCh11_CheckConvoyLoss();
        if (GradoCh11_IsConvoyLost() || CheckFlag(EVFLAG_GAMEOVER))
            return "ch11_convoy_lost";
    }
    if (ch == GRADO_CHAPTER_CH15)
    {
        GradoCh15_CheckPostAction();
        if (!GradoCh15_IsEnvoyAlive() || CheckFlag(EVFLAG_GAMEOVER))
            return "ch15_envoy_died";
    }
    if (CheckFlag(EVFLAG_GAMEOVER))
        return "gameover_flag_set";
    return NULL;
}

/* Production Enemy Staff AI matching src/cp_script.c:386 (AiTryDoStaff BEFORE weapon attack!)
 * and src/cp_staff.c (AiStaffSleepBerserk / AiStaffSilence / AiStaffHealMendRecover / AiStaffPhysicRescue):
 * - Status staves (Sleep / Silence / Berserk): exact FE8 range 1..GetUnitMagBy2Range(foe),
 *   exact GetOffensiveStaffAccuracy(foe, target) >= 5, real 1RN BattleRoll1RN(hit, FALSE),
 *   real durability consumption via UnitUpdateUsedItem, and 5-turn SetUnitStatus on hit!
 * - Healing staves (Heal / Mend / Recover / Physic): range 1 or 1..GetUnitMagBy2Range(foe),
 *   real GetUnitItemHealAmount + AddUnitHp + UnitUpdateUsedItem on injured allied units!
 * Returns: 1 = staff action performed, 0 = no valid staff action, -1 = legality violation. */
static int LegalTryEnemyStaffAction(
    struct Unit * foe, const int moveDist[32][32], int maxMov,
    struct LegalSimChapterReport * rep)
{
    int oldX = foe->xPos, oldY = foe->yPos;
    int s, x, y, ti;
    struct Unit * bestTarget = NULL;
    int bestSlot = -1, bestX = -1, bestY = -1, bestMaxR = 0;
    int bestStatus = UNIT_STATUS_NONE, bestIsStatus = 0;
    int bestReqExp = -1, bestScore = -999999;

    if (foe->statusIndex == UNIT_STATUS_SILENCED
        || foe->statusIndex == UNIT_STATUS_BERSERK
        || LegalIsStatusIncapacitated(foe))
        return 0;

    for (s = 0; s < UNIT_ITEM_COUNT; s++)
    {
        u16 item = foe->items[s];
        u16 sid;
        int reqExp, maxR;

        if (item == 0)
            break;
        if (!(GetItemAttributes(item) & IA_STAFF))
            continue;
        if (CanUnitUseStaff(foe, item) != TRUE)
            continue;

        sid = GetItemIndex(item);
        reqExp = GetItemRequiredExp(item);
        if (reqExp < bestReqExp)
            continue;

        if (sid == ITEM_STAFF_SLEEP || sid == ITEM_STAFF_SILENCE || sid == ITEM_STAFF_BERSERK)
        {
            int statusOut = (sid == ITEM_STAFF_SLEEP) ? UNIT_STATUS_SLEEP
                : (sid == ITEM_STAFF_SILENCE) ? UNIT_STATUS_SILENCED : UNIT_STATUS_BERSERK;
            maxR = GetUnitMagBy2Range(foe);
            if (maxR < 1) maxR = 1;

            for (ti = 1; ti < FACTION_PURPLE; ti++)
            {
                struct Unit * target = GetUnit(ti);
                if (!LegalIsUnitOnMap(target) || AreUnitsAllied(foe->index, target->index))
                    continue;
                if (sid == ITEM_STAFF_SILENCE)
                {
                    if (target->statusIndex == UNIT_STATUS_SILENCED)
                        continue;
                    if (!LegalUnitCanUseAnyMagicOrStaff(target))
                        continue;
                }
                else
                {
                    if (target->statusIndex != UNIT_STATUS_NONE)
                        continue;
                    if (!LegalUnitHasUsableWeaponOrStaff(target))
                        continue;
                }

                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        int d, acc, sc;
                        struct Unit tmpFoe;
                        if (moveDist[y][x] > maxMov || !LegalCanStopOn(foe, x, y))
                            continue;
                        d = LegalManhattan(x, y, target->xPos, target->yPos);
                        if (d < 1 || d > maxR)
                            continue;
                        tmpFoe = *foe;
                        tmpFoe.xPos = (s8)x;
                        tmpFoe.yPos = (s8)y;
                        acc = GetOffensiveStaffAccuracy(&tmpFoe, target);
                        if (acc < 5)
                            continue;
                        if (sid == ITEM_STAFF_SILENCE)
                        {
                            u16 eq = GetUnitEquippedWeapon(target);
                            sc = acc + GetUnitPower(target);
                            if (eq != 0 && (GetItemAttributes(eq) & IA_MAGIC))
                                sc *= 2;
                        }
                        else
                        {
                            sc = acc + target->level;
                        }
                        if (reqExp > bestReqExp || sc > bestScore)
                        {
                            bestReqExp = reqExp;
                            bestScore = sc;
                            bestTarget = target;
                            bestSlot = s;
                            bestX = x;
                            bestY = y;
                            bestMaxR = maxR;
                            bestStatus = statusOut;
                            bestIsStatus = 1;
                        }
                    }
                }
            }
        }
        else if (sid == ITEM_STAFF_HEAL || sid == ITEM_STAFF_MEND
                 || sid == ITEM_STAFF_RECOVER || sid == ITEM_STAFF_PHYSIC)
        {
            maxR = (sid == ITEM_STAFF_PHYSIC) ? GetUnitMagBy2Range(foe) : 1;
            if (maxR < 1) maxR = 1;

            for (ti = 1; ti < FACTION_PURPLE; ti++)
            {
                struct Unit * ally = GetUnit(ti);
                int maxHp, hpMissingPct;
                if (ally == foe || !LegalIsUnitOnMap(ally) || !AreUnitsAllied(foe->index, ally->index))
                    continue;
                maxHp = GetUnitMaxHp(ally);
                if (maxHp <= 0 || ally->curHP >= maxHp)
                    continue;
                hpMissingPct = 100 - (ally->curHP * 100) / maxHp;

                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        int d, sc;
                        if (moveDist[y][x] > maxMov || !LegalCanStopOn(foe, x, y))
                            continue;
                        d = LegalManhattan(x, y, ally->xPos, ally->yPos);
                        if (d < 1 || d > maxR)
                            continue;
                        sc = hpMissingPct * 10 + (maxHp - ally->curHP);
                        if (reqExp > bestReqExp || sc > bestScore)
                        {
                            bestReqExp = reqExp;
                            bestScore = sc;
                            bestTarget = ally;
                            bestSlot = s;
                            bestX = x;
                            bestY = y;
                            bestMaxR = maxR;
                            bestStatus = UNIT_STATUS_NONE;
                            bestIsStatus = 0;
                        }
                    }
                }
            }
        }
    }

    if (bestTarget == NULL || bestSlot < 0)
        return 0;

    if (!LegalVerifyMoveStep(foe, oldX, oldY, bestX, bestY, rep))
        return -1;
    foe->xPos = (s8)bestX;
    foe->yPos = (s8)bestY;

    {
        int d = LegalManhattan(foe->xPos, foe->yPos, bestTarget->xPos, bestTarget->yPos);
        if (d < 1 || d > bestMaxR)
        {
            rep->rangeViolations++;
            return -1;
        }
    }

    if (bestIsStatus)
    {
        int hit = GetOffensiveStaffAccuracy(foe, bestTarget);
        s8 landed;
        gBattleStats.config = BATTLE_CONFIG_REAL;
        landed = BattleRoll1RN((u16)hit, FALSE);
        UnitUpdateUsedItem(foe, bestSlot);
        if (landed == TRUE)
        {
            SetUnitStatus(bestTarget, bestStatus);
            rep->enemyStatusStaffHits++;
        }
    }
    else
    {
        int healAmt = GetUnitItemHealAmount(foe, foe->items[bestSlot]);
        AddUnitHp(bestTarget, healAmt);
        UnitUpdateUsedItem(foe, bestSlot);
    }

    rep->enemyStaffCasts++;
    foe->state |= (US_UNSELECTABLE | US_HAS_MOVED);
    rep->enemyPhaseActions++;
    return 1;
}

/* Execute ONE legal Enemy Phase action for `foe`: respects status incapacitation,
 * AI_B_03 stationary guard AI, production AiTryDoStaff BEFORE weapon attacks (src/cp_script.c:386),
 * real UNIT_MOV(foe) + class terrain cost tables, ALL usable weapon slots, ALL non-allied
 * targets (FACTION_BLUE and FACTION_GREEN via real AreUnitsAllied), and real linked bmbattle.c! */
static int LegalActEnemyUnit(
    struct Unit * foe, struct LegalSimChapterReport * rep)
{
    int moveDist[32][32];
    int oldX = foe->xPos, oldY = foe->yPos;
    int cannotMoveToAttack = (foe->ai1 == AI_A_03 || (foe->ai_config & AI_UNIT_CONFIG_FLAG_STAY) != 0) ? 1 : 0;
    int cannotAdvance = (foe->ai2 == AI_B_03 || (foe->ai_config & AI_UNIT_CONFIG_FLAG_STAY) != 0) ? 1 : 0;
    int maxMov = cannotMoveToAttack ? 0 : UNIT_MOV(foe);
    int x, y, s, staffRes, hasUsableWeapon = 0, hasBallista = 0;

    if ((foe->state & US_UNSELECTABLE) != 0)
    {
        rep->doubleActionViolations++;
        return 0;
    }

    if (LegalIsStatusIncapacitated(foe))
        return 0;

    LegalComputeMoveMapFrom(foe, oldX, oldY, maxMov, moveDist);

    /* 0. Production AI (src/cp_script.c:386): try AiTryDoStaff BEFORE attacking with a weapon! */
    staffRes = LegalTryEnemyStaffAction(foe, moveDist, maxMov, rep);
    if (staffRes < 0)
        return 0;
    if (staffRes > 0)
        return 1;

    /* 0b. Production AI_A_06 (src/cp_data.c::gAiScript_DoNothing): non-combat looter/escaper
     *     never initiates weapon attacks in Phase A, then runs Phase B AI_B_05 (loot chests
     *     with Chest Key/Lockpick -> switch to AI_B_0C) and AI_B_0C (route to chapter red
     *     escape point and exit map, matching src/cp_script.c::AiScriptCmd_10_DoLooting). */
    if (foe->ai1 == AI_A_06)
    {
        if (foe->ai2 == AI_B_05)
        {
            int keySlot = GetUnitKeyItemSlotForTerrain(foe, TERRAIN_CHEST_FULL);
            u8 chestMask[32][32];
            int hasChest = 0;

            memset(chestMask, 0, sizeof(chestMask));
            if (keySlot >= 0)
            {
                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        if (gBmMapTerrain[y][x] == TERRAIN_CHEST_FULL && IsThereClosedChestAt((s8)x, (s8)y))
                        {
                            chestMask[y][x] = 1;
                            hasChest = 1;
                        }
                    }
                }
            }

            if (hasChest)
            {
                int gDist[32][32];
                int bestX = oldX, bestY = oldY, bestD = 9999;

                LegalComputeGlobalDistToTargets(foe, chestMask, 0, gDist);
                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        if (moveDist[y][x] <= maxMov && LegalCanStopOn(foe, x, y) && gDist[y][x] < bestD)
                        {
                            bestD = gDist[y][x];
                            bestX = x;
                            bestY = y;
                        }
                    }
                }
                if (!LegalVerifyMoveStep(foe, oldX, oldY, bestX, bestY, rep))
                    return 0;
                foe->xPos = (s8)bestX;
                foe->yPos = (s8)bestY;

                if (chestMask[bestY][bestX])
                {
                    struct ExecTrace lootTr;
                    int stillHasChest = 0, cx, cy;

                    UnitUpdateUsedItem(foe, keySlot);
                    gActiveUnit = foe;
                    memset(&lootTr, 0, sizeof(lootTr));
                    sDispatchCallEvent = 1;
                    sActiveExecTrace = &lootTr;
                    StartAvailableChestTileEvent((s8)bestX, (s8)bestY);
                    sDispatchCallEvent = 0;
                    sActiveExecTrace = NULL;
                    foe->state |= US_DROP_ITEM;
                    gBmMapTerrain[bestY][bestX] = TERRAIN_CHEST_EMPTY;

                    if (GetUnitKeyItemSlotForTerrain(foe, TERRAIN_CHEST_FULL) >= 0)
                    {
                        for (cy = 0; cy < gBmMapSize.y; cy++)
                            for (cx = 0; cx < gBmMapSize.x; cx++)
                                if (gBmMapTerrain[cy][cx] == TERRAIN_CHEST_FULL && IsThereClosedChestAt((s8)cx, (s8)cy))
                                    stillHasChest = 1;
                    }
                    if (!stillHasChest)
                        foe->ai2 = AI_B_0C;
                }

                foe->state |= (US_UNSELECTABLE | US_HAS_MOVED);
                rep->enemyPhaseActions++;
                return 1;
            }
            /* No reachable chest or no key left -> switch to escape AI_B_0C immediately. */
            foe->ai2 = AI_B_0C;
        }

        if (foe->ai2 == AI_B_0C)
        {
            /* Mirror providers/cp_data.c::gRedAiEscapePoints (CHAPTER_L_2 -> (8, 0)). */
            int escX = -1, escY = -1;
            if (gPlaySt.chapterIndex == CHAPTER_L_2)
            {
                escX = 8;
                escY = 0;
            }
            if (escX >= 0 && escY >= 0 && escX < gBmMapSize.x && escY < gBmMapSize.y)
            {
                u8 escMask[32][32];
                int gDist[32][32];
                int bestX = oldX, bestY = oldY, bestD = 9999;

                memset(escMask, 0, sizeof(escMask));
                escMask[escY][escX] = 1;
                LegalComputeGlobalDistToTargets(foe, escMask, 0, gDist);
                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        if (moveDist[y][x] <= maxMov && LegalCanStopOn(foe, x, y) && gDist[y][x] < bestD)
                        {
                            bestD = gDist[y][x];
                            bestX = x;
                            bestY = y;
                        }
                    }
                }
                if (!LegalVerifyMoveStep(foe, oldX, oldY, bestX, bestY, rep))
                    return 0;
                foe->xPos = (s8)bestX;
                foe->yPos = (s8)bestY;
                if (bestX == escX && bestY == escY)
                {
                    ClearUnit(foe);
                    rep->enemyPhaseActions++;
                    return 1;
                }
            }
        }

        foe->state |= (US_UNSELECTABLE | US_HAS_MOVED);
        rep->enemyPhaseActions++;
        return 1;
    }

    if ((UNIT_CATTRIBUTES(foe) & CA_BALLISTAE) != 0 && GetBallistaItemAt(oldX, oldY) != 0)
        hasBallista = 1;

    for (s = 0; s < UNIT_ITEM_COUNT; s++)
    {
        u16 item = foe->items[s];
        if (item != 0 && GetItemIndex(item) != ITEM_NIGHTMARE && CanUnitUseWeapon(foe, item) == TRUE)
        {
            hasUsableWeapon = 1;
            break;
        }
    }
    if (!hasUsableWeapon && !hasBallista)
    {
        foe->state |= (US_UNSELECTABLE | US_HAS_MOVED);
        rep->enemyPhaseActions++;
        return 1;
    }

    /* 1. Try legal attack on ANY reachable non-allied unit (FACTION_BLUE or FACTION_GREEN,
     *    matching production AiAttemptOffensiveAction -> !AreUnitsAllied) across EVERY usable
     *    weapon slot in foe->items[0..UNIT_ITEM_COUNT-1] AND any armed ballista at (oldX, oldY)! */
    {
        struct Unit * bestTarget = NULL;
        int bestX = -1, bestY = -1, bestSlot = -1, bestDist = 0, bestScore = -999999;
        int bestIsBallista = 0;
        int ti;

        if (hasBallista)
        {
            u16 blstItem = (u16)GetBallistaItemAt(oldX, oldY);
            int bMinR = GetItemMinRange(blstItem);
            int bMaxR = GetItemMaxRange(blstItem);
            for (ti = 1; ti < FACTION_PURPLE; ti++)
            {
                struct Unit * target = GetUnit(ti);
                int d, dmg, sc;
                struct BattleUnit fBu, tBu;
                if (!LegalIsUnitOnMap(target) || AreUnitsAllied(foe->index, target->index))
                    continue;
                d = LegalManhattan(oldX, oldY, target->xPos, target->yPos);
                if (d < bMinR || d > bMaxR)
                    continue;
                ComputeProductionBattleStats(foe, BU_ISLOT_BALLISTA, target, d, &fBu, &tBu);
                dmg = (fBu.battleAttack > tBu.battleDefense) ? (fBu.battleAttack - tBu.battleDefense) : 0;
                if (dmg <= 0 || fBu.battleEffectiveHitRate <= 0)
                    continue;
                sc = dmg * 10 + fBu.battleEffectiveHitRate + 80; /* uncounterable ballista shot */
                if (dmg >= target->curHP) sc += 500;
                if (sc > bestScore)
                {
                    bestScore = sc;
                    bestTarget = target;
                    bestX = oldX;
                    bestY = oldY;
                    bestSlot = BU_ISLOT_BALLISTA;
                    bestDist = d;
                    bestIsBallista = 1;
                }
            }
        }

        for (s = 0; s < UNIT_ITEM_COUNT; s++)
        {
            u16 wpn = foe->items[s];
            int minR, maxR;
            if (wpn == 0 || GetItemIndex(wpn) == ITEM_NIGHTMARE || CanUnitUseWeapon(foe, wpn) != TRUE)
                continue;
            minR = GetItemMinRange(wpn);
            maxR = GetItemMaxRange(wpn);

            for (ti = 1; ti < FACTION_PURPLE; ti++)
            {
                struct Unit * target = GetUnit(ti);
                if (!LegalIsUnitOnMap(target) || AreUnitsAllied(foe->index, target->index))
                    continue;
                for (y = 0; y < gBmMapSize.y; y++)
                {
                    for (x = 0; x < gBmMapSize.x; x++)
                    {
                        int d, dmg, hits, sc;
                        struct Unit tmpFoe;
                        struct BattleUnit fBu, tBu;
                        if (moveDist[y][x] > maxMov || !LegalCanStopOn(foe, x, y))
                            continue;
                        d = LegalManhattan(x, y, target->xPos, target->yPos);
                        if (d < minR || d > maxR)
                            continue;

                        tmpFoe = *foe;
                        tmpFoe.xPos = (s8)x;
                        tmpFoe.yPos = (s8)y;
                        ComputeProductionBattleStats(&tmpFoe, s, target, d, &fBu, &tBu);
                        dmg = (fBu.battleAttack > tBu.battleDefense) ? (fBu.battleAttack - tBu.battleDefense) : 0;
                        hits = (fBu.battleSpeed >= tBu.battleSpeed + BATTLE_FOLLOWUP_SPEED_THRESHOLD) ? 2 : 1;
                        sc = dmg * hits * 10 + fBu.battleEffectiveHitRate;
                        if (dmg * hits >= target->curHP) sc += 500;
                        if (!tBu.canCounter) sc += 80;
                        if (sc > bestScore)
                        {
                            bestScore = sc;
                            bestTarget = target;
                            bestX = x;
                            bestY = y;
                            bestSlot = s;
                            bestDist = d;
                            bestIsBallista = 0;
                        }
                    }
                }
            }
        }

        if (bestTarget != NULL && bestIsBallista)
        {
            struct Trap * trap = FindActiveBallistaTrapAt(oldX, oldY);
            u16 blstItem = (u16)GetBallistaItemAt(oldX, oldY);
            int bMinR = GetItemMinRange(blstItem);
            int bMaxR = GetItemMaxRange(blstItem);
            if (trap == NULL || bestDist != LegalManhattan(oldX, oldY, bestTarget->xPos, bestTarget->yPos)
                || bestDist < bMinR || bestDist > bMaxR)
            {
                rep->rangeViolations++;
                return 0;
            }
            gActionData.scriptedBattleHits = 0;
            foe->ballistaIndex = (u8)(trap - sTestTraps);
            foe->state |= US_IN_BALLISTA;
            BattleGenerateBallistaReal(foe, bestTarget);
            foe->state &= ~US_IN_BALLISTA;
            trap->data[TRAP_EXTDATA_BLST_ITEMUSES] = (s8)GetItemUses(gBattleActor.weapon);
            UpdateUnitFromBattle(foe, &gBattleActor);
            UpdateUnitFromBattle(bestTarget, &gBattleTarget);
            if (bestTarget->curHP <= 0)
            {
                bestTarget->curHP = 0;
                bestTarget->state |= US_DEAD;
            }
            rep->enemyBallistaShots++;
            rep->enemyPhaseCombats++;
            foe->state |= (US_UNSELECTABLE | US_HAS_MOVED);
            rep->enemyPhaseActions++;
            return 1;
        }
        if (bestTarget != NULL && bestSlot >= 0)
        {
            if (!LegalVerifyMoveStep(foe, oldX, oldY, bestX, bestY, rep))
                return 0;
            foe->xPos = (s8)bestX;
            foe->yPos = (s8)bestY;
            if (!LegalExecuteCombat(foe, bestSlot, bestTarget, bestDist, rep))
                return 0;
            rep->enemyPhaseCombats++;
            foe->state |= (US_UNSELECTABLE | US_HAS_MOVED);
            rep->enemyPhaseActions++;
            return 1;
        }
    }

    /* 2. Stationary or range-guard enemy (AI_B_03) holds tile when no target is in range;
     *    pursuing enemy advances legally toward nearest reachable non-allied unit! */
    if (!cannotAdvance)
    {
        u8 hostileMask[32][32];
        int gDist[32][32];
        int ti, hasHostile = 0;
        int bestX = oldX, bestY = oldY, bestD = 9999;

        memset(hostileMask, 0, sizeof(hostileMask));
        for (ti = 1; ti < FACTION_PURPLE; ti++)
        {
            struct Unit * target = GetUnit(ti);
            if (LegalIsUnitOnMap(target) && !AreUnitsAllied(foe->index, target->index))
            {
                hostileMask[target->yPos][target->xPos] = 1;
                hasHostile = 1;
            }
        }
        if (hasHostile)
        {
            LegalComputeGlobalDistToTargets(foe, hostileMask, 1, gDist);
            for (y = 0; y < gBmMapSize.y; y++)
            {
                for (x = 0; x < gBmMapSize.x; x++)
                {
                    if (moveDist[y][x] <= maxMov && LegalCanStopOn(foe, x, y) && gDist[y][x] < bestD)
                    {
                        bestD = gDist[y][x];
                        bestX = x;
                        bestY = y;
                    }
                }
            }
        }
        if (!LegalVerifyMoveStep(foe, oldX, oldY, bestX, bestY, rep))
            return 0;
        foe->xPos = (s8)bestX;
        foe->yPos = (s8)bestY;
    }

    foe->state |= (US_UNSELECTABLE | US_HAS_MOVED);
    rep->enemyPhaseActions++;
    return 1;
}

/* Run ONE chapter through strict alternating Player / Enemy / NPC Phase bounded turn loop.
 * Requires legal movement, 1-action-per-turn, start-of-phase terrain recovery before turn
 * events (src/bm.c:104-110), required-NPC/Lord survival, and objective clear! */
/* Shared helper executing one Blue unit action PLUS any bound follow-up finisher and/or
 * bound healer(s) (`discussion_r5025637386`), used by BOTH the Restore pre-pass and the
 * main Player Phase pass loop so follow-up plans are never discarded! */
static int LegalRunUnitWithFollowUps(
    struct Unit * u, u8 ch, const struct ChapterEventGroup * grp,
    const struct ROMChapterData * rom, int turn,
    u64 * ioReservedFinisherMask, u64 * ioReservedHealerMask,
    int * ioSeized, int * ioEscaped, int * ioShopVisits, int * ioHealsClaimed,
    struct LegalSimChapterReport * rep)
{
    struct LegalBoundFinisher boundFin;
    struct LegalBoundHeal boundHeal1;
    struct LegalBoundHeal boundHeal2;
    memset(&boundFin, 0, sizeof(boundFin));
    memset(&boundHeal1, 0, sizeof(boundHeal1));
    memset(&boundHeal2, 0, sizeof(boundHeal2));
    if (!LegalActBlueUnit(
            u, ch, grp, rom, turn, NULL, -1, -1,
            ioReservedFinisherMask, ioReservedHealerMask,
            &boundFin, &boundHeal1,
            ioSeized, ioEscaped, ioShopVisits, ioHealsClaimed, rep))
    {
        rep->failReason = (rep->teleportViolations > 0) ? "teleport_violation"
            : (rep->doubleActionViolations > 0) ? "double_action_violation"
            : (rep->rangeViolations > 0) ? "range_violation" : "blue_action_failed";
        return 0;
    }
    if (boundFin.valid && LegalIsUnitOnMap(boundFin.foe)
        && LegalIsUnitOnMap(boundFin.ally)
        && (boundFin.ally->state & US_UNSELECTABLE) == 0)
    {
        struct LegalBoundFinisher dummyFin;
        int avX = boundHeal1.valid ? boundHeal1.x : -1;
        int avY = boundHeal1.valid ? boundHeal1.y : -1;
        if (!LegalActBlueUnit(
                boundFin.ally, ch, grp, rom, turn, &boundFin, avX, avY,
                ioReservedFinisherMask, ioReservedHealerMask,
                &dummyFin, &boundHeal2,
                ioSeized, ioEscaped, ioShopVisits, ioHealsClaimed, rep))
        {
            rep->failReason = (rep->teleportViolations > 0) ? "teleport_violation"
                : (rep->doubleActionViolations > 0) ? "double_action_violation"
                : (rep->rangeViolations > 0) ? "range_violation" : "blue_action_failed";
            return 0;
        }
    }
    if (boundHeal1.valid && !LegalExecuteBoundHeal(&boundHeal1, rep))
    {
        rep->failReason = "bound_heal_failed";
        return 0;
    }
    if (boundHeal2.valid && !LegalExecuteBoundHeal(&boundHeal2, rep))
    {
        rep->failReason = "bound_heal_failed";
        return 0;
    }
    return 1;
}

static int LegalSimRunChapter(
    u8 ch, int maxTurns, struct LegalSimChapterReport * rep)
{
    const struct ChapterEventGroup * grp = GetChapterEventDataPointer(ch);
    const struct ROMChapterData * rom = GetROMChapterStruct(ch);
    int turn, seized = 0, escaped = 0, clearedByTurnEvent = 0, shopVisits = 0;

    memset(rep, 0, sizeof(*rep));
    EXPECT(grp != NULL && rom != NULL);

    for (turn = 1; turn <= maxTurns; turn++)
    {
        int i, pass, healsClaimed = 0;
        u64 reservedFinisherMask = 0ULL;
        u64 reservedHealerMask = 0ULL;
        const char * lossReason;

        rep->turns++;
        gPlaySt.chapterTurnNumber = (u16)turn;

        /* ==================== PLAYER PHASE ==================== */
        gPlaySt.faction = FACTION_BLUE;
        for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
        {
            struct Unit * u = GetUnit(i);
            if (LegalIsUnitOnMap(u))
                u->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        }

        LegalTickStartOfPhaseStatus(FACTION_BLUE, rep);
        LegalApplyStartOfPhaseTerrainRecovery(FACTION_BLUE, rep);
        LegalRunTurnEvents(ch, grp, turn, FACTION_BLUE, &clearedByTurnEvent, rep);
        lossReason = LegalCheckRequiredLossConditions(ch);
        if (lossReason != NULL)
        {
            rep->failReason = lossReason;
            return 0;
        }
        if (LegalIsObjectiveCleared(ch, rom, seized, escaped, clearedByTurnEvent))
        {
            rep->bossDefeated = LegalIsBossDead(ch);
            rep->ok = 1;
            return 1;
        }

        /* Restore-priority pre-pass: if any deployed blue ally has a restorable negative status
         * (Sleep/Silence/Berserk/Petrify), let a healer with usable ITEM_STAFF_RESTORE spend
         * their 1 turn action curing them FIRST (legal FE8 player turn ordering!). */
        {
            int anyAfflicted = 0;
            for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
            {
                struct Unit * ally = GetUnit(i);
                if (LegalIsUnitOnMap(ally) && LegalIsStatusRestorable(ally))
                {
                    anyAfflicted = 1;
                    break;
                }
            }
            if (anyAfflicted)
            {
                for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
                {
                    struct Unit * h = GetUnit(i);
                    int rs, hasRestore = 0;
                    if (!LegalIsUnitOnMap(h) || (h->state & US_UNSELECTABLE) != 0)
                        continue;
                    if (LegalIsStatusIncapacitated(h) || h->statusIndex == UNIT_STATUS_BERSERK)
                        continue;
                    for (rs = 0; rs < UNIT_ITEM_COUNT; rs++)
                    {
                        if (GetItemIndex(h->items[rs]) == ITEM_STAFF_RESTORE
                            && CanUnitUseStaff(h, h->items[rs]) == TRUE)
                        {
                            hasRestore = 1;
                            break;
                        }
                    }
                    if (!hasRestore)
                        continue;
                    if (!LegalRunUnitWithFollowUps(
                            h, ch, grp, rom, turn,
                            &reservedFinisherMask, &reservedHealerMask,
                            &seized, &escaped, &shopVisits, &healsClaimed, rep))
                        return 0;
                    lossReason = LegalCheckRequiredLossConditions(ch);
                    if (lossReason != NULL)
                    {
                        rep->failReason = lossReason;
                        return 0;
                    }
                    if (LegalIsObjectiveCleared(ch, rom, seized, escaped, clearedByTurnEvent))
                    {
                        rep->bossDefeated = LegalIsBossDead(ch);
                        rep->ok = 1;
                        return 1;
                    }
                }
            }
        }

        /* Count any blue units still incapacitated by Sleep/Petrify/Berserk ONCE per Player Phase */
        for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
        {
            struct Unit * u = GetUnit(i);
            if (LegalIsUnitOnMap(u) && (LegalIsStatusIncapacitated(u) || u->statusIndex == UNIT_STATUS_BERSERK))
                rep->statusSkippedTurns++;
        }

        /* Pass 0: Escort carrier (CH-11/CH-15);
         * Pass 1: Frontline vanguard (Duessel/Cormag/Gerik/Dozla);
         * Pass 2: Amelia;
         * Pass 3: Pegasus Lord-rescuers (act before foot units crowd Amelia's adjacent tiles);
         * Pass 4/5: Remaining fighters & Healers (Healers run in Pass 4 if healsClaimed > 0).
         * Every unit acts AT MOST ONCE per turn (strictly enforced by US_UNSELECTABLE!). */
        for (pass = 0; pass < 6; pass++)
        {
            for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
            {
                struct Unit * u = GetUnit(i);
                int isHealer, isCarry, isAm, isVanguard, isPeg;
                u8 cid;
                if (!LegalIsUnitOnMap(u) || (u->state & US_UNSELECTABLE) != 0)
                    continue;
                if (LegalIsStatusIncapacitated(u) || u->statusIndex == UNIT_STATUS_BERSERK)
                    continue;
                cid = u->pCharacterData->number;
                isHealer = (cid == GRADO_CHAR_NATASHA || cid == GRADO_CHAR_ELNA
                         || cid == GRADO_CHAR_LARACHEL
                         || (cid == GRADO_CHAR_SALEH && ch == GRADO_CHAPTER_CHFINAL)) ? 1 : 0;
                isCarry  = ((u->state & US_RESCUING) != 0
                         && !(ch == GRADO_CHAPTER_CH17
                              && LegalEstimateEnemyThreatAt(u, u->xPos, u->yPos, NULL) > 0)) ? 1 : 0;
                isAm     = (cid == GRADO_CHAR_AMELIA) ? 1 : 0;
                isVanguard = (cid == GRADO_CHAR_DUESSEL || cid == GRADO_CHAR_CORMAG
                           || cid == GRADO_CHAR_GERIK || cid == GRADO_CHAR_DOZLA
                           || (cid == GRADO_CHAR_SALEH && ch == GRADO_CHAPTER_CH17)) ? 1 : 0;
                isPeg    = ((UNIT_CATTRIBUTES(u) & CA_PEGASUS) != 0) ? 1 : 0;

                if (pass == 0 && !isCarry)
                {
                    int preHeal = 0;
                    if (ch == GRADO_CHAPTER_CHFINAL && isHealer)
                    {
                        int stSlot, bestReach = 0;
                        for (stSlot = 0; stSlot < UNIT_ITEM_COUNT; stSlot++)
                        {
                            u16 stItem = u->items[stSlot];
                            u16 stId = GetItemIndex(stItem);
                            if (stItem != 0 && SimIsHealStaffId(stId) && CanUnitUseStaff(u, stItem))
                            {
                                int stReach = (stId == ITEM_STAFF_PHYSIC) ? GetUnitMagBy2Range(u) : 1;
                                if (stReach > bestReach)
                                    bestReach = stReach;
                            }
                        }
                        if (bestReach > 0)
                        {
                            int ai;
                            for (ai = FACTION_BLUE + 1; ai < FACTION_GREEN; ai++)
                            {
                                struct Unit * ally = GetUnit(ai);
                                if (ally == NULL || ally == u || !LegalIsUnitOnMap(ally))
                                    continue;
                                if (ally->curHP < GetUnitMaxHp(ally)
                                    && LegalManhattan(u->xPos, u->yPos, ally->xPos, ally->yPos)
                                        <= UNIT_MOV(u) + bestReach)
                                {
                                    preHeal = 1;
                                    break;
                                }
                            }
                        }
                    }
                    if (ch == GRADO_CHAPTER_CH16 && turn >= 2
                        && ((isHealer && (UNIT_CATTRIBUTES(u) & CA_MOUNTEDAID) != 0)
                            || cid == GRADO_CHAR_TANA)
                        && gPlaySt.partyGoldAmount >= 1000u
                        && (SimConvoyCountItemId(ITEM_ELIXIR) < 6
                            || SimConvoyCountItemId(ITEM_AXE_SILVER) < 1
                            || SimConvoyCountItemId(ITEM_LANCE_SILVER) < 1))
                    {
                        preHeal = 1;
                    }
                    if (!preHeal)
                        continue;
                }
                if (pass == 1 && !isVanguard)
                    continue;
                if (pass == 2 && !isAm)
                    continue;
                if (pass == 3 && (!isPeg || (ch == GRADO_CHAPTER_CH17 && (u->state & US_RESCUING) != 0)))
                    continue;
                /* If a vanguard claimed a same-turn boss heal (e.g. Duessel vs BOSS-DREAM),
                 * let Healers act in Pass 4 BEFORE remaining units block the healer's tile! */
                if (healsClaimed > 0)
                {
                    if (pass == 4 && (!isHealer || (u->state & US_RESCUING) != 0))
                        continue;
                }
                else
                {
                    if (pass == 4 && (isHealer || (ch == GRADO_CHAPTER_CH17 && (u->state & US_RESCUING) != 0)))
                        continue;
                }

                if (!LegalRunUnitWithFollowUps(
                        u, ch, grp, rom, turn,
                        &reservedFinisherMask, &reservedHealerMask,
                        &seized, &escaped, &shopVisits, &healsClaimed, rep))
                    return 0;

                lossReason = LegalCheckRequiredLossConditions(ch);
                if (lossReason != NULL)
                {
                    rep->failReason = lossReason;
                    return 0;
                }
                if (LegalIsObjectiveCleared(ch, rom, seized, escaped, clearedByTurnEvent))
                {
                    rep->bossDefeated = LegalIsBossDead(ch);
                    rep->ok = 1;
                    return 1;
                }
            }
        }

        /* ==================== ENEMY PHASE ==================== */
        gPlaySt.faction = FACTION_RED;
        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * foe = GetUnit(i);
            if (LegalIsUnitOnMap(foe))
                foe->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        }

        LegalTickStartOfPhaseStatus(FACTION_RED, rep);
        LegalApplyStartOfPhaseTerrainRecovery(FACTION_RED, rep);
        LegalRunTurnEvents(ch, grp, turn, FACTION_RED, &clearedByTurnEvent, rep);
        lossReason = LegalCheckRequiredLossConditions(ch);
        if (lossReason != NULL)
        {
            rep->failReason = lossReason;
            return 0;
        }

        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * foe = GetUnit(i);
            if (!LegalIsUnitOnMap(foe) || (foe->state & US_UNSELECTABLE) != 0)
                continue;
            if (LegalIsStatusIncapacitated(foe))
            {
                rep->statusSkippedTurns++;
                continue;
            }

            if (!LegalActEnemyUnit(foe, rep))
            {
                rep->failReason = (rep->teleportViolations > 0) ? "enemy_teleport_violation"
                    : (rep->doubleActionViolations > 0) ? "enemy_double_action_violation"
                    : (rep->rangeViolations > 0) ? "enemy_range_violation" : "enemy_action_failed";
                return 0;
            }

            lossReason = LegalCheckRequiredLossConditions(ch);
            if (lossReason != NULL)
            {
                rep->failReason = lossReason;
                return 0;
            }
            if (LegalIsObjectiveCleared(ch, rom, seized, escaped, clearedByTurnEvent))
            {
                rep->bossDefeated = LegalIsBossDead(ch);
                rep->ok = 1;
                return 1;
            }
        }

        /* ==================== NPC PHASE ==================== */
        gPlaySt.faction = FACTION_GREEN;
        for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
        {
            struct Unit * npc = GetUnit(i);
            if (LegalIsUnitOnMap(npc))
                npc->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        }

        LegalTickStartOfPhaseStatus(FACTION_GREEN, rep);
        LegalApplyStartOfPhaseTerrainRecovery(FACTION_GREEN, rep);
        LegalRunTurnEvents(ch, grp, turn, FACTION_GREEN, &clearedByTurnEvent, rep);
        lossReason = LegalCheckRequiredLossConditions(ch);
        if (lossReason != NULL)
        {
            rep->failReason = lossReason;
            return 0;
        }
        if (LegalIsObjectiveCleared(ch, rom, seized, escaped, clearedByTurnEvent))
        {
            rep->bossDefeated = LegalIsBossDead(ch);
            rep->ok = 1;
            return 1;
        }
    }

    rep->bossDefeated = LegalIsBossDead(ch);
    rep->ok = 0;
    rep->failReason = "turn_limit_exceeded";
    return 0;
}

static void RunLegalTurnClearabilitySuite(void)
{
    u8 curCh = CHAPTER_L_PROLOGUE;
    u8 visitedMask[22];
    int visitedCount = 0;
    int firstChapter = 1;
    struct Unit endgameBlueSnap[62];
    u16 endgameConvoySnap[200];
    int hasEndgameSnap = 0;

    memset(visitedMask, 0, sizeof(visitedMask));
    sUseControlledRn = 0;
    InitRN(0x135b); /* deterministic campaign RN seed for pure-type Armory/Vendor shop schedules (#694) */

    /* 1. Self-contained chronological 20-mandatory-chapter legal-turn campaign (CH-00 -> CH-FINAL) */
    while (visitedCount < 22)
    {
        int chIdx = FindChapterIndex(curCh);
        const struct ChapterEventGroup * grp;
        struct EndingTransitionScan trScan;
        struct NoGrindSimReport depDummy;
        struct LegalSimChapterReport chRep;
        u8 ch;

        EXPECT(chIdx >= 0 && !kChapters[chIdx].isOptional);
        EXPECT(!visitedMask[chIdx]);
        visitedMask[chIdx] = 1;
        visitedCount++;

        ch = kChapters[chIdx].ch;
        grp = GetChapterEventDataPointer(ch);
        EXPECT(grp != NULL);

        SimBeginChapter(ch, firstChapter, 0);
        firstChapter = 0;

        /* Between-chapter Prep promotions from genuinely earned convoy crests/seals */
        SimPromoteEligibleParty(ch);
        if (ch >= GRADO_CHAPTER_CH12)
        {
            SimTryPromoteFromConvoy(GetUnitFromCharId(GRADO_CHAR_FRANZ),   ITEM_KNIGHTCREST);
            SimTryPromoteFromConvoy(GetUnitFromCharId(GRADO_CHAR_VANESSA), ITEM_ELYSIANWHIP);
            SimTryPromoteFromConvoy(GetUnitFromCharId(GRADO_CHAR_KNOLL),   ITEM_GUIDINGRING);
            SimTryPromoteFromConvoy(GetUnitFromCharId(GRADO_CHAR_MARISA),  ITEM_HEROCREST);
        }

        /* Spawn authentic Turn-1 enemies, NPCs, and auto-join allies ONLY (NO pre-spawned waves!) */
        kChapters[chIdx].initFn();
        if (ch == GRADO_CHAPTER_CH11)
            GradoCh11_PayPostPrepSubsidy();

        /* Legal deployment-bounded squad on EXACT sGradoCh*DeploySlots coordinates */
        memset(&depDummy, 0, sizeof(depDummy));
        SimSelectAndPositionDeployment(ch, grp, &depDummy);
        LegalPrepEquipDeployedUnits(ch);
        LegalBumpOverlappingUnits();

        /* Save authentic endgame squad right before CH-FINAL for the CH-FINAL blocked-route control */
        if (ch == GRADO_CHAPTER_CHFINAL)
        {
            int si;
            for (si = 0; si < 62; si++)
                endgameBlueSnap[si] = *GetUnit(FACTION_BLUE + 1 + si);
            memcpy(endgameConvoySnap, sTestConvoyItems, sizeof(endgameConvoySnap));
            hasEndgameSnap = 1;
        }

        {
            int chMaxTurns = (ch == GRADO_CHAPTER_CHFINAL) ? 45 : 30;
            if (!LegalSimRunChapter(ch, chMaxTurns, &chRep))
            {
                fprintf(stderr,
                    "Legal-turn clearability failed on %s (ch=%u): reason=%s turns=%d pAct=%d eAct=%d eCbt=%d eStf=%d rst=%d skp=%d tp=%d da=%d rng=%d\n",
                    kChapters[chIdx].name, (unsigned)ch,
                    chRep.failReason ? chRep.failReason : "unknown",
                    chRep.turns, chRep.playerPhaseActions, chRep.enemyPhaseActions,
                    chRep.enemyPhaseCombats, chRep.enemyStaffCasts, chRep.restoresExecuted,
                    chRep.statusSkippedTurns, chRep.teleportViolations,
                    chRep.doubleActionViolations, chRep.rangeViolations);
                FailTest("legal-turn chapter clearability failed", __LINE__);
            }

            EXPECT(chRep.ok == 1);
            EXPECT(chRep.turns >= 1 && chRep.turns <= chMaxTurns);
        }
        EXPECT(chRep.playerPhaseActions > 0);
        EXPECT(chRep.teleportViolations == 0);
        EXPECT(chRep.doubleActionViolations == 0);
        EXPECT(chRep.rangeViolations == 0);

        sLegalTurnChaptersCleared++;
        sLegalTurnTotalTurns += chRep.turns;
        sLegalTurnPlayerActions += chRep.playerPhaseActions;
        sLegalTurnEnemyPhaseActions += chRep.enemyPhaseActions;
        sLegalTurnEnemyPhaseCombats += chRep.enemyPhaseCombats;
        sLegalTurnEnemyBallistaShots += chRep.enemyBallistaShots;
        sLegalTurnEnemyStaffCasts += chRep.enemyStaffCasts;
        sLegalTurnEnemyStatusStaffHits += chRep.enemyStatusStaffHits;
        sLegalTurnTurnEventsFired += chRep.turnEventsFired;
        sLegalTurnHealsExecuted += chRep.healsExecuted;
        sLegalTurnRestoresExecuted += chRep.restoresExecuted;
        sLegalTurnStatusSkippedTurns += chRep.statusSkippedTurns;
        sLegalTurnTerrainHealsApplied += chRep.terrainHealsApplied;
        sLegalTurnTerrainHpRestored += chRep.terrainHpRestored;
        sLegalTurnChestsOpened += chRep.chestsOpened;
        sLegalTurnHpDrainHitsObserved += chRep.hpDrainHitsObserved;
        sLegalTurnTeleportViolations += chRep.teleportViolations;
        sLegalTurnDoubleActionViolations += chRep.doubleActionViolations;
        sLegalTurnRangeViolations += chRep.rangeViolations;
        if (ch == GRADO_CHAPTER_CH16 && chRep.ch16FissuresOpened)
            sLegalTurnCh16FissuresOpened = 1;

        /* Release any rescued unit cleanly before post-clear & next chapter */
        {
            int bi;
            for (bi = FACTION_BLUE + 1; bi < FACTION_GREEN; bi++)
            {
                struct Unit * bu = GetUnit(bi);
                if (bu != NULL && (bu->state & US_RESCUING) != 0)
                {
                    struct Unit * r = (bu->rescue != 0) ? GetUnit(bu->rescue) : NULL;
                    if (r != NULL && UNIT_FACTION(r) == FACTION_BLUE)
                        UnitDrop(bu, bu->xPos, bu->yPos);
                    else
                    {
                        bu->state &= ~US_RESCUING;
                        bu->rescue = 0;
                    }
                }
            }
        }

        /* Execute real post-clear stipend/choice cleanup (Phase 4) — on CH-16 run the real
         * ending EventScr so EventScr_GradoCh16_Turn4Quake (TILECHANGE 0/1) fires if cleared early! */
        if (ch == GRADO_CHAPTER_CH16)
        {
            struct ExecTrace endTr;
            memset(&endTr, 0, sizeof(endTr));
            RunEventScr(grp->endingSceneEvents, &endTr);
            if (gBmMapTerrain[7][11] == TERRAIN_CLIFF && gBmMapTerrain[7][12] == TERRAIN_CLIFF
                && gBmMapTerrain[9][11] == TERRAIN_CLIFF && gBmMapTerrain[9][12] == TERRAIN_CLIFF)
                sLegalTurnCh16FissuresOpened = 1;
        }
        else
        {
            SimChapterPhase4_PostClearAndCleanup(ch, 0, &depDummy);
        }

        /* Follow REAL MNC2 / MNC4 transition */
        EXPECT(ScanEndingTransitions(ch, grp->endingSceneEvents, &trScan) == 1);
        if (ch == GRADO_CHAPTER_CHFINAL)
        {
            EXPECT(trScan.mnc4Count == 1 && trScan.mnc2Count == 0);
            break;
        }
        else if (kChapters[chIdx].nextOptionalCh >= 0)
        {
            curCh = (u8)kChapters[chIdx].nextMandatoryCh;
        }
        else
        {
            EXPECT(trScan.mnc2Count == 1 && trScan.mnc4Count == 0);
            curCh = (u8)trScan.mnc2Dests[0];
        }
    }

    EXPECT(visitedCount == 20);
    EXPECT(sLegalTurnChaptersCleared == 20);
    EXPECT(sLegalTurnTotalTurns > 0);
    EXPECT(sLegalTurnPlayerActions > 0);
    EXPECT(sLegalTurnEnemyPhaseActions > 0);
    EXPECT(sLegalTurnEnemyPhaseCombats > 0);
    EXPECT(sLegalTurnTurnEventsFired > 0);
    EXPECT(sLegalTurnCh16FissuresOpened == 1);
    EXPECT(sLegalTurnHealsExecuted > 0);
    EXPECT(sLegalTurnTerrainHealsApplied > 0);
    EXPECT(sLegalTurnTerrainHpRestored > 0);
    EXPECT(sLegalTurnChestsOpened > 0);
    EXPECT(sLegalTurnTeleportViolations == 0);
    EXPECT(sLegalTurnDoubleActionViolations == 0);
    EXPECT(sLegalTurnRangeViolations == 0);

    /* 1b. CH-02 AI_A_06/AI_B_05 Thief X7 chest-looting & AI_B_0C north escape control (#669):
     *     Verify LegalActEnemyUnit advances Thief X7 from (9,7) toward (14,5) on EP1 (no Turn-1
     *     loot), loots East Vault chest (14,5) on EP2 consuming ITEM_CHESTKEY and gaining
     *     ITEM_BOOSTER_HP with US_DROP_ITEM + switching to AI_B_0C, and escapes at (8,0) by EP5. */
    {
        struct Unit * thief;
        struct LegalSimChapterReport thiefRep;
        int ep, escaped = 0, lootedTurn = 0, hasRobe = 0, si;

        ResetWorld(CHAPTER_L_2, 0, 1);
        GradoCh02_InitOpeningState();
        thief = GetUnitFromCharId(GRADO_CHAR_CH02_INGRID_THIEF);
        EXPECT(thief != NULL);
        EXPECT(thief->xPos == 9 && thief->yPos == 7);
        EXPECT(thief->ai1 == AI_A_06 && thief->ai2 == AI_B_05);
        EXPECT(IsThereClosedChestAt(14, 5) == TRUE);

        /* Clear non-thief red/green blockers along the northern corridor to test pure movement/loot/escape */
        for (si = FACTION_GREEN + 1; si < FACTION_PURPLE; si++)
        {
            struct Unit * u = GetUnit(si);
            if (u != NULL && u != thief && u->pCharacterData != NULL)
                ClearUnit(u);
        }

        memset(&thiefRep, 0, sizeof(thiefRep));
        gPlaySt.faction = FACTION_RED;
        for (ep = 1; ep <= 6; ep++)
        {
            thief->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
            EXPECT(LegalActEnemyUnit(thief, &thiefRep) == 1);
            if (ep == 1)
            {
                EXPECT(thief->xPos != 9 || thief->yPos != 7);
                EXPECT(IsThereClosedChestAt(14, 5) == TRUE);
                EXPECT(thief->ai2 == AI_B_05);
            }
            if (lootedTurn == 0 && !IsThereClosedChestAt(14, 5))
            {
                lootedTurn = ep;
                EXPECT(thief->xPos == 14 && thief->yPos == 5);
                EXPECT((thief->state & US_DROP_ITEM) != 0);
                EXPECT(thief->ai2 == AI_B_0C);
                for (si = 0; si < UNIT_ITEM_COUNT; si++)
                {
                    EXPECT(GetItemIndex(thief->items[si]) != ITEM_CHESTKEY);
                    if (GetItemIndex(thief->items[si]) == ITEM_BOOSTER_HP)
                        hasRobe = 1;
                }
                EXPECT(hasRobe == 1);
            }
            if (!LegalIsUnitOnMap(thief))
            {
                escaped = ep;
                break;
            }
        }
        EXPECT(lootedTurn == 2);
        EXPECT(escaped >= 4 && escaped <= 6);
        EXPECT(thiefRep.teleportViolations == 0 && thiefRep.doubleActionViolations == 0);
    }

    /* 2. Secondary-ranged-weapon control (Review 6374177413 Finding 1 / 4948249734):
     *    CH-11 Krahl carries Steel Axe in slot 0 (range 1) and Longbow in slot 1 (range 2-3).
     *    Verify BOTH LegalEstimateEnemyThreatAt detects the range 2-3 Longbow threat while
     *    Steel Axe remains in slot 0 AND LegalActEnemyUnit selects, equips, and fires the
     *    Longbow at range 3 and range 2 with real durability loss! */
    {
        struct Unit * krahl;
        struct Unit * target;
        struct LegalSimChapterReport secRep;
        int i, longbowUsesBefore;

        ResetWorld(GRADO_CHAPTER_CH11, 0, 1);
        GradoCh11_InitOpeningState();
        krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);
        target = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(krahl != NULL && target != NULL);
        EXPECT(GetItemIndex(krahl->items[0]) == ITEM_AXE_STEEL);
        EXPECT(GetItemIndex(krahl->items[1]) == ITEM_BOW_LONGBOW);
        EXPECT(CanUnitUseWeapon(krahl, krahl->items[1]) == TRUE);
        EXPECT(krahl->xPos == 14 && krahl->yPos == 8 && krahl->ai2 == AI_B_03);

        /* Isolate Krahl + single deployed target so threat and combat are unambiguously Krahl's */
        for (i = FACTION_BLUE + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * u = GetUnit(i);
            if (u != NULL && u != krahl && u != target && u->pCharacterData != NULL)
                u->state |= US_DEAD;
        }
        target->maxHP = 45;
        target->curHP = 45;
        target->def = 6;
        target->spd = 0;
        target->lck = 0;

        /* Path A: LegalEstimateEnemyThreatAt MUST detect range 1 Steel Axe, range 2 & range 3
         * Longbow threat while Steel Axe remains in slot 0 (taking max per enemy, not summing
         * slots), and return 0 at range 4! */
        EXPECT(LegalEstimateEnemyThreatAt(target, 13, 8, NULL) > 0); /* range 1 (Steel Axe) */
        EXPECT(LegalEstimateEnemyThreatAt(target, 12, 8, NULL) > 0); /* range 2 (secondary Longbow) */
        EXPECT(LegalEstimateEnemyThreatAt(target, 11, 8, NULL) > 0); /* range 3 (secondary Longbow) */
        EXPECT(LegalEstimateEnemyThreatAt(target, 10, 8, NULL) == 0); /* range 4 (out of range) */

        /* Path B: LegalActEnemyUnit at range 3 MUST equip Longbow from slot 1 and execute real combat */
        target->xPos = 11;
        target->yPos = 8;
        longbowUsesBefore = ITEM_USES(krahl->items[1]);
        memset(&secRep, 0, sizeof(secRep));
        InitRN(0x2468);
        EXPECT(LegalActEnemyUnit(krahl, &secRep) == 1);
        EXPECT(secRep.enemyPhaseCombats == 1);
        EXPECT(secRep.rangeViolations == 0 && secRep.teleportViolations == 0 && secRep.doubleActionViolations == 0);
        EXPECT(gBattleStats.range == 3);
        EXPECT(GetItemIndex(gBattleActor.weaponBefore) == ITEM_BOW_LONGBOW);
        EXPECT(GetItemIndex(krahl->items[0]) == ITEM_BOW_LONGBOW);
        EXPECT(GetItemIndex(krahl->items[1]) == ITEM_AXE_STEEL);
        EXPECT(target->curHP < target->maxHP);
        EXPECT(ITEM_USES(krahl->items[0]) < longbowUsesBefore);

        /* Path C: Re-equip Steel Axe to slot 0 and verify range 2 also selects & equips Longbow */
        EquipUnitItemSlot(krahl, 1);
        EXPECT(GetItemIndex(krahl->items[0]) == ITEM_AXE_STEEL);
        EXPECT(GetItemIndex(krahl->items[1]) == ITEM_BOW_LONGBOW);
        krahl->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        target->curHP = target->maxHP;
        target->xPos = 12;
        target->yPos = 8;
        longbowUsesBefore = ITEM_USES(krahl->items[1]);
        memset(&secRep, 0, sizeof(secRep));
        EXPECT(LegalActEnemyUnit(krahl, &secRep) == 1);
        EXPECT(secRep.enemyPhaseCombats == 1 && secRep.rangeViolations == 0);
        EXPECT(gBattleStats.range == 2);
        EXPECT(GetItemIndex(gBattleActor.weaponBefore) == ITEM_BOW_LONGBOW);
        EXPECT(GetItemIndex(krahl->items[0]) == ITEM_BOW_LONGBOW);
        EXPECT(target->curHP < target->maxHP);
        EXPECT(ITEM_USES(krahl->items[0]) < longbowUsesBefore);

        sLegalTurnSecondaryWeaponControlVerified = 1;
    }

    /* 3. Exposed-escort negative control (Review 6374177413 Finding 2 / 4948249871):
     *    Prove enemies both PURSUE and ATTACK/KILL hostile green NPCs (!AreUnitsAllied) and
     *    fail CH-15 when the required green Rausten Envoy is left unguarded! */
    {
        struct Unit * amelia;
        struct Unit * envoy;
        struct Unit * fighter = NULL;
        struct LegalSimChapterReport pursueRep, escortRep;
        int i;

        /* 3a. Pursuit direction check: place green Envoy WEST (4,3) of CH-15 Fighter (11,3)
         *     and Amelia EAST (17,11) — Fighter MUST pursue WEST toward the nearer green Envoy! */
        ResetWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        EXPECT(amelia != NULL && envoy != NULL);
        for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
        {
            struct Unit * bu = GetUnit(i);
            if (bu != NULL && bu != amelia && bu->pCharacterData != NULL)
                bu->state |= US_DEAD;
        }
        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * ru = GetUnit(i);
            if (ru != NULL && LegalIsUnitOnMap(ru) && ru->pClassData->number == CLASS_FIGHTER)
            {
                fighter = ru;
                break;
            }
        }
        EXPECT(fighter != NULL && fighter->xPos == 14 && fighter->yPos == 5);
        EXPECT(AreUnitsAllied(fighter->index, envoy->index) == 0);
        amelia->xPos = 23;
        amelia->yPos = 15;
        envoy->xPos = 4;
        envoy->yPos = 5;
        memset(&pursueRep, 0, sizeof(pursueRep));
        EXPECT(LegalActEnemyUnit(fighter, &pursueRep) == 1);
        EXPECT(pursueRep.enemyPhaseCombats == 0 && pursueRep.teleportViolations == 0);
        EXPECT(fighter->xPos < 14); /* Pursued WEST toward green Envoy, NOT east toward Amelia! */

        /* 3b. Full-chapter exposed-escort failure: place green Envoy unguarded at (11,5) near
         *     CH-15 enemies while unarmed Amelia stays safely south-west at (1,14) -> enemies
         *     MUST target & kill the green Envoy and fail LegalSimRunChapter with ch15_envoy_died! */
        ResetWorld(GRADO_CHAPTER_CH15, 0, 1);
        GradoCh15_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
        EXPECT(amelia != NULL && envoy != NULL);
        for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
        {
            struct Unit * bu = GetUnit(i);
            if (bu != NULL && bu != amelia && bu->pCharacterData != NULL)
                bu->state |= US_DEAD;
        }
        UnitClearInventory(amelia);
        amelia->xPos = 1;
        amelia->yPos = 14;
        amelia->maxHP = 40;
        amelia->curHP = 40;
        envoy->xPos = 11;
        envoy->yPos = 5;
        envoy->curHP = 15;
        InitRN(0x2468);
        EXPECT(LegalSimRunChapter(GRADO_CHAPTER_CH15, 10, &escortRep) == 0);
        EXPECT(escortRep.ok == 0 && escortRep.enemyPhaseCombats > 0);
        EXPECT(escortRep.failReason != NULL && strcmp(escortRep.failReason, "ch15_envoy_died") == 0);
        EXPECT(!GradoCh15_IsEnvoyAlive() && CheckFlag(EVFLAG_GAMEOVER));
        EXPECT(!(amelia->state & US_DEAD) && amelia->curHP > 0);
        EXPECT(escortRep.teleportViolations == 0 && escortRep.doubleActionViolations == 0 && escortRep.rangeViolations == 0);

        sLegalTurnExposedEscortRejected = 1;
    }

    /* 4. Regeneration-sensitive negative control (Review 6374177413 Finding 3 / 4948249955):
     *    BOSS-DREAM sits on CHFINAL (10,2) TERRAIN_GATE_CASTLE (10% of 72 maxHP = +7 HP per
     *    Enemy Phase start, BEFORE phase events per src/bm.c:104-110). Prove a low-DPS attacker
     *    (100% class-cap-legal Sniper firing Longbow from range 3 for 4 dmg/turn, which would
     *    kill a 72 HP boss in ~18 hits without recovery) is completely out-healed by start-of-
     *    phase terrain recovery and FAILS LegalSimRunChapter with 0 Nosferatu drain! */
    {
        static const struct UnitDefinition kRegenSniper[] = {
            { .charIndex = GRADO_CHAR_NEIMI, .classIndex = CLASS_SNIPER_F, .allegiance = FACTION_ID_BLUE, .level = 15, .xPosition = 10, .yPosition = 5, .items = { ITEM_BOW_LONGBOW, ITEM_BOW_LONGBOW } },
            { 0 },
        };
        struct Unit * dream;
        struct Unit * amelia;
        struct Unit * sniper;
        struct BattleUnit aBu, dBu;
        struct LegalSimChapterReport healProbe, regenRep;
        int i, dmgPerHit, hits;

        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        GradoChFinal_InitOpeningState();
        dream = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(dream != NULL && amelia != NULL);
        EXPECT(dream->xPos == 14 && dream->yPos == 2);
        EXPECT(gBmMapTerrain[2][14] == TERRAIN_PILLAR);
        /* Test start-of-phase terrain recovery contract by placing a 10%-regen Castle Gate under BOSS-DREAM */
        gBmMapTerrain[2][14] = TERRAIN_GATE_CASTLE;
        EXPECT(GetTerrainHealAmount(TERRAIN_GATE_CASTLE) == 10);
        EXPECT(dream->maxHP == 72);
        EXPECT((dream->maxHP * GetTerrainHealAmount(TERRAIN_GATE_CASTLE)) / 100 == 7);

        /* Direct start-of-phase recovery verification: 65 -> 72 (+7 HP) */
        dream->curHP = 65;
        memset(&healProbe, 0, sizeof(healProbe));
        EXPECT(LegalApplyStartOfPhaseTerrainRecovery(FACTION_RED, &healProbe) == 7);
        EXPECT(dream->curHP == 72 && healProbe.terrainHealsApplied == 1 && healProbe.terrainHpRestored == 7);

        /* Remove non-boss enemies so ONLY BOSS-DREAM remains; park unarmed Amelia safely south */
        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * ru = GetUnit(i);
            if (ru != NULL && ru != dream && ru->pCharacterData != NULL)
                ru->state |= US_DEAD;
        }
        for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
        {
            struct Unit * gu = GetUnit(i);
            if (gu != NULL && gu->pCharacterData != NULL)
                gu->state |= US_DEAD;
        }
        UnitClearInventory(amelia);
        amelia->xPos = 13;
        amelia->yPos = 18;
        amelia->maxHP = 40;
        amelia->curHP = 40;

        LoadUnits(kRegenSniper);
        sniper = GetUnitFromCharId(GRADO_CHAR_NEIMI);
        EXPECT(sniper != NULL);
        sniper->xPos = 14;
        sniper->yPos = 5;
        sniper->maxHP = 40;
        sniper->curHP = 40;
        sniper->pow = 24; /* Legal within CLASS_SNIPER_F cap (24): 24 + 5 (Longbow) - 25 (22 Def + 3 Gate) = 4 dmg/turn <= 7 HP/turn regen */
        sniper->skl = 28;
        sniper->spd = 13; /* 1 hit per Player Phase at range 3 */
        sniper->lck = 30;
        sniper->def = 15;
        sniper->res = 15;
        sniper->ranks[ITYPE_BOW] = WPN_EXP_A;

        ComputeProductionBattleStats(sniper, 0, dream, 3, &aBu, &dBu);
        dmgPerHit = (aBu.battleAttack > dBu.battleDefense) ? (aBu.battleAttack - dBu.battleDefense) : 0;
        hits = (aBu.battleSpeed >= dBu.battleSpeed + BATTLE_FOLLOWUP_SPEED_THRESHOLD) ? 2 : 1;
        /* Positive damage (4 <= 7) at range 3 (0 counter, 0 Nosferatu drain): without +7 HP/turn
         * terrain recovery, 25 turns (~23 hits * 4 = 92 dmg) would kill 72 HP BOSS-DREAM! */
        EXPECT(dmgPerHit > 0 && dmgPerHit <= 7 && hits == 1 && !dBu.canCounter);

        InitRN(0x2468);
        EXPECT(LegalSimRunChapter(GRADO_CHAPTER_CHFINAL, 25, &regenRep) == 0);
        EXPECT(regenRep.ok == 0 && regenRep.bossDefeated == 0);
        EXPECT(regenRep.turns == 25);
        EXPECT(regenRep.failReason != NULL && strcmp(regenRep.failReason, "turn_limit_exceeded") == 0);
        EXPECT(regenRep.hpDrainHitsObserved == 0);
        EXPECT(regenRep.terrainHealsApplied >= 18 && regenRep.terrainHpRestored >= 72);
        EXPECT(!(dream->state & US_DEAD) && dream->curHP >= 65);
        EXPECT(regenRep.teleportViolations == 0 && regenRep.doubleActionViolations == 0 && regenRep.rangeViolations == 0);

        sLegalTurnRegenNegControlVerified = 1;
    }

    /* 5. Enemy Staff AI, Sleep, Silence & Status-Tick Controls (Review 6385205195 Finding 2 / 4957325899):
     *    Exercise CH-10 Weiss ({ ITEM_DARK_FLUX, ITEM_STAFF_SLEEP }, AI_B_03 stationary) so
     *    production AiTryDoStaff runs BEFORE weapon attacks (src/cp_script.c:386):
     *    (a) Weiss casts Sleep at distance 2 (inside BOTH Flux 1-2 and Sleep 1..Mag/2 range!)
     *        -> consumes Sleep durability via UnitUpdateUsedItem, applies 5-turn UNIT_STATUS_SLEEP
     *        on 1RN hit, and does NOT substitute a Flux attack;
     *    (b) Real 1RN miss consumes durability without applying status;
     *    (c) Slept blue unit CANNOT act on Player Phase, CANNOT counterattack in BattleGenerateReal,
     *        ticks down 5->4->3->2->1->0 via LegalTickStartOfPhaseStatus, and resumes acting
     *        and counterattacking once status expires;
     *    (d) UNIT_STATUS_SILENCED blocks magic tomes & staves via real CanUnitUseWeapon/CanUnitUseStaff;
     *    (e) Enemy healing staff AI heals an injured enemy ally before weapon attacks & decrements uses! */
    {
        const struct ChapterEventGroup * ch10Grp = GetChapterEventDataPointer(GRADO_CHAPTER_CH10);
        const struct ROMChapterData * ch10Rom = GetROMChapterStruct(GRADO_CHAPTER_CH10);
        struct Unit * weiss;
        struct Unit * amelia;
        struct Unit * knoll;
        struct Unit * assassin = NULL;
        struct LegalSimChapterReport slRep, tickRep, actRep, healAiRep;
        struct BattleUnit aBu, dBu;
        int i, sleepUsesBefore, acc, missFound = 0;
        int seized = 0, escaped = 0, shopVisits = 0, healsClaimed = 0;

        /* 5a. Sleep priority over Flux + 1RN hit + durability decrement + action/counter/tick restrictions */
        ResetWorld(GRADO_CHAPTER_CH10, 0, 1);
        GradoCh10_InitOpeningState();
        weiss = GetUnitFromCharId(GRADO_CHAR_WEISS);
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        knoll = GetUnitFromCharId(GRADO_CHAR_KNOLL);
        EXPECT(weiss != NULL && amelia != NULL && knoll != NULL);
        EXPECT(GetItemIndex(weiss->items[0]) == ITEM_DARK_FLUX);
        EXPECT(GetItemIndex(weiss->items[1]) == ITEM_STAFF_SLEEP);
        EXPECT(weiss->ai2 == AI_B_03);
        EXPECT(CanUnitUseStaff(weiss, weiss->items[1]) == TRUE);
        EXPECT(GetUnitMagBy2Range(weiss) >= 5);

        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * ru = GetUnit(i);
            if (ru != NULL && ru != weiss && LegalIsUnitOnMap(ru))
            {
                if (assassin == NULL && ru->pClassData->number == CLASS_MYRMIDON)
                    assassin = ru;
                else
                    ru->state |= US_DEAD;
            }
        }
        EXPECT(assassin != NULL);
        /* Park Knoll out of Sleep range and assassin dead during Weiss's Sleep check */
        knoll->state |= US_DEAD;
        assassin->state |= US_DEAD;

        /* Place armed Amelia (D Lances so her fallback Steel Lance is usable!) at (8,7) —
         * distance 2 from Weiss (8,9), inside BOTH Flux & Sleep range! */
        amelia->xPos = 10;
        amelia->yPos = 11;
        amelia->maxHP = 40;
        amelia->curHP = 40;
        amelia->def = 14;
        amelia->res = 0; /* Ensures exact GetOffensiveStaffAccuracy == 100% for deterministic 1RN hit */
        if (amelia->ranks[ITYPE_LANCE] < WPN_EXP_D)
            amelia->ranks[ITYPE_LANCE] = WPN_EXP_D;
        EXPECT(CanUnitUseWeapon(amelia, amelia->items[0]) == TRUE);
        acc = GetOffensiveStaffAccuracy(weiss, amelia);
        EXPECT(acc == 100);
        sleepUsesBefore = ITEM_USES(weiss->items[1]);
        EXPECT(sleepUsesBefore == 3);

        memset(&slRep, 0, sizeof(slRep));
        InitRN(0x2468);
        EXPECT(LegalActEnemyUnit(weiss, &slRep) == 1);
        EXPECT(slRep.enemyStaffCasts == 1 && slRep.enemyStatusStaffHits == 1);
        EXPECT(slRep.enemyPhaseCombats == 0); /* Chose Sleep BEFORE Flux! */
        EXPECT(slRep.rangeViolations == 0 && slRep.teleportViolations == 0 && slRep.doubleActionViolations == 0);
        EXPECT(ITEM_USES(weiss->items[1]) == sleepUsesBefore - 1);
        EXPECT(amelia->statusIndex == UNIT_STATUS_SLEEP && amelia->statusDuration == 5);

        /* Slept blue unit CANNOT act on Player Phase */
        memset(&actRep, 0, sizeof(actRep));
        EXPECT(LegalActBlueUnit(amelia, GRADO_CHAPTER_CH10, ch10Grp, ch10Rom, 2,
                                NULL, -1, -1, NULL, NULL, NULL, NULL,
                                &seized, &escaped, &shopVisits, &healsClaimed, &actRep) == 0);
        EXPECT(actRep.playerPhaseActions == 0 && amelia->xPos == 10 && amelia->yPos == 11);

        /* Slept blue unit CANNOT counterattack in real linked src/bmbattle.c::BattleGenerateReal */
        assassin->state &= ~US_DEAD;
        assassin->xPos = 10;
        assassin->yPos = 10;
        assassin->curHP = assassin->maxHP;
        EXPECT(LegalExecuteCombat(assassin, 0, amelia, 1, &actRep) == 1);
        EXPECT(gBattleTarget.canCounter == FALSE && gBattleTarget.weapon == 0);
        EXPECT(assassin->curHP == assassin->maxHP); /* Took 0 counterattack damage! */
        assassin->state |= US_DEAD;

        /* Start-of-phase status tick: 5 -> 4 -> 3 -> 2 -> 1 (still asleep) -> 0 (wakes up!) */
        memset(&tickRep, 0, sizeof(tickRep));
        for (i = 4; i >= 1; i--)
        {
            EXPECT(LegalTickStartOfPhaseStatus(FACTION_BLUE, &tickRep) == 0);
            EXPECT(amelia->statusIndex == UNIT_STATUS_SLEEP && amelia->statusDuration == i);
            EXPECT(LegalActBlueUnit(amelia, GRADO_CHAPTER_CH10, ch10Grp, ch10Rom, 2,
                                    NULL, -1, -1, NULL, NULL, NULL, NULL,
                                    &seized, &escaped, &shopVisits, &healsClaimed, &actRep) == 0);
        }
        EXPECT(LegalTickStartOfPhaseStatus(FACTION_BLUE, &tickRep) == 1);
        EXPECT(tickRep.statusExpirations == 1);
        EXPECT(amelia->statusIndex == UNIT_STATUS_NONE && amelia->statusDuration == 0);

        /* After natural status expiry, Amelia CAN act normally AND CAN counterattack! */
        amelia->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        amelia->curHP = amelia->maxHP;
        assassin->state &= ~US_DEAD;
        ComputeProductionBattleStats(assassin, 0, amelia, 1, &aBu, &dBu);
        EXPECT(dBu.canCounter == TRUE && dBu.weapon != 0);
        EXPECT(LegalActBlueUnit(amelia, GRADO_CHAPTER_CH10, ch10Grp, ch10Rom, 7,
                                NULL, -1, -1, NULL, NULL, NULL, NULL,
                                &seized, &escaped, &shopVisits, &healsClaimed, &actRep) == 1);
        EXPECT(actRep.playerPhaseActions == 1);

        /* 5b. Real 1RN miss control: durability still decrements, status stays UNIT_STATUS_NONE */
        amelia->xPos = 10;
        amelia->yPos = 11;
        SetUnitStatus(amelia, UNIT_STATUS_NONE);
        amelia->res = (s8)(GetUnitPower(weiss) + 4); /* Drops offensive staff accuracy into ~15-35% band */
        acc = GetOffensiveStaffAccuracy(weiss, amelia);
        EXPECT(acc >= 5 && acc < 80);
        for (i = 1; i <= 64 && !missFound; i++)
        {
            struct LegalSimChapterReport missRep;
            int usesPre;
            weiss->items[1] = (u16)MakeNewItem(ITEM_STAFF_SLEEP);
            weiss->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
            SetUnitStatus(amelia, UNIT_STATUS_NONE);
            usesPre = ITEM_USES(weiss->items[1]);
            memset(&missRep, 0, sizeof(missRep));
            InitRN(i * 137 + 19);
            EXPECT(LegalActEnemyUnit(weiss, &missRep) == 1);
            EXPECT(missRep.enemyStaffCasts == 1 && missRep.enemyPhaseCombats == 0);
            EXPECT(ITEM_USES(weiss->items[1]) == usesPre - 1);
            if (missRep.enemyStatusStaffHits == 0 && amelia->statusIndex == UNIT_STATUS_NONE)
                missFound = 1;
        }
        EXPECT(missFound == 1);

        /* 5c. UNIT_STATUS_SILENCED blocks magic tomes and staves via real src/bmitem.c & enemy AI */
        knoll->state &= ~US_DEAD;
        SetUnitStatus(knoll, UNIT_STATUS_SILENCED);
        EXPECT(GetItemIndex(knoll->items[0]) == ITEM_DARK_FLUX);
        EXPECT(CanUnitUseWeapon(knoll, knoll->items[0]) == FALSE);
        SetUnitStatus(weiss, UNIT_STATUS_SILENCED);
        EXPECT(CanUnitUseWeapon(weiss, weiss->items[0]) == FALSE);
        EXPECT(CanUnitUseStaff(weiss, weiss->items[1]) == FALSE);
        {
            struct LegalSimChapterReport silRep;
            weiss->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
            memset(&silRep, 0, sizeof(silRep));
            EXPECT(LegalActEnemyUnit(weiss, &silRep) == 1);
            EXPECT(silRep.enemyStaffCasts == 0 && silRep.enemyPhaseCombats == 0);
        }
        SetUnitStatus(weiss, UNIT_STATUS_NONE);

        /* 5d. Enemy healing staff AI: heals injured enemy ally before weapon attack & decrements uses */
        weiss->items[1] = (u16)MakeNewItem(ITEM_STAFF_MEND);
        weiss->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        assassin->state &= ~US_DEAD;
        assassin->xPos = 10;
        assassin->yPos = 12; /* Adjacent to Weiss (10,13) */
        assassin->curHP = 10;
        {
            int mendUsesBefore = ITEM_USES(weiss->items[1]);
            int allyHpBefore = assassin->curHP;
            memset(&healAiRep, 0, sizeof(healAiRep));
            EXPECT(LegalActEnemyUnit(weiss, &healAiRep) == 1);
            EXPECT(healAiRep.enemyStaffCasts == 1 && healAiRep.enemyPhaseCombats == 0);
            EXPECT(assassin->curHP > allyHpBefore);
            EXPECT(ITEM_USES(weiss->items[1]) == mendUsesBefore - 1);
        }

        sLegalTurnSleepControlVerified = 1;
    }

    /* 6. Restore Staff Recovery Control (Review 6385205195 Finding 2 / 4957325899):
     *    Exercise a deployed C-rank healer (Elna) casting ITEM_STAFF_RESTORE on a unit slept by
     *    CH-10 Weiss -> confirm status clears, Restore durability decrements, the restored unit
     *    acts normally on the next turn, AND full LegalSimRunChapter on CH-10 with Weiss Sleep +
     *    healer Restore clears cleanly with 0 violations! */
    {
        static const struct UnitDefinition kRestoreSquad[] = {
            { .charIndex = GRADO_CHAR_ELNA,    .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 9,  .xPosition = 10, .yPosition = 7, .items = { ITEM_STAFF_RESTORE, ITEM_STAFF_MEND } },
            { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 7,  .yPosition = 6, .items = { ITEM_LANCE_SILVER, ITEM_VULNERARY } },
            { 0 },
        };
        const struct ChapterEventGroup * ch10Grp = GetChapterEventDataPointer(GRADO_CHAPTER_CH10);
        const struct ROMChapterData * ch10Rom = GetROMChapterStruct(GRADO_CHAPTER_CH10);
        struct Unit * weiss;
        struct Unit * amelia;
        struct Unit * elna;
        struct Unit * knoll;
        struct LegalSimChapterReport resRep, ch10Rep;
        struct BattleUnit aBu, dBu;
        int i, restoreSlot, restoreUsesBefore, sleepUsesBefore;
        int seized = 0, escaped = 0, shopVisits = 0, healsClaimed = 0;

        ResetWorld(GRADO_CHAPTER_CH10, 0, 1);
        GradoCh10_InitOpeningState();
        LoadUnits(kRestoreSquad);
        weiss = GetUnitFromCharId(GRADO_CHAR_WEISS);
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        elna = GetUnitFromCharId(GRADO_CHAR_ELNA);
        knoll = GetUnitFromCharId(GRADO_CHAR_KNOLL);
        EXPECT(weiss != NULL && amelia != NULL && elna != NULL && knoll != NULL);

        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * ru = GetUnit(i);
            if (ru != NULL && ru != weiss && LegalIsUnitOnMap(ru))
                ru->state |= US_DEAD;
        }
        knoll->state |= US_DEAD;
        GetUnitFromCharId(GRADO_CHAR_DUESSEL)->state |= US_DEAD;

        amelia->xPos = 10;
        amelia->yPos = 11;
        amelia->maxHP = 40;
        amelia->curHP = 40;
        amelia->res = 0; /* 100% Sleep accuracy from Weiss at distance 2 */
        if (amelia->ranks[ITYPE_LANCE] < WPN_EXP_D)
            amelia->ranks[ITYPE_LANCE] = WPN_EXP_D;
        EXPECT(CanUnitUseWeapon(amelia, amelia->items[0]) == TRUE);
        elna->xPos = 12;
        elna->yPos = 11;
        elna->maxHP = 30;
        elna->curHP = 30;
        elna->res = 20;
        restoreSlot = GetUnitItemSlot(elna, ITEM_STAFF_RESTORE);
        EXPECT(restoreSlot >= 0 && CanUnitUseStaff(elna, elna->items[restoreSlot]) == TRUE);
        restoreUsesBefore = ITEM_USES(elna->items[restoreSlot]);
        sleepUsesBefore = ITEM_USES(weiss->items[1]);

        /* Step 1: Turn 1 Enemy Phase — Weiss casts Sleep on Amelia! */
        memset(&resRep, 0, sizeof(resRep));
        InitRN(0x2468);
        EXPECT(LegalActEnemyUnit(weiss, &resRep) == 1);
        EXPECT(resRep.enemyStaffCasts == 1 && resRep.enemyStatusStaffHits == 1);
        EXPECT(ITEM_USES(weiss->items[1]) == sleepUsesBefore - 1);
        EXPECT(amelia->statusIndex == UNIT_STATUS_SLEEP && amelia->statusDuration == 5);

        /* Step 2: Turn 2 Player Phase — tick 5->4 (still asleep), Amelia blocked, Elna casts Restore! */
        EXPECT(LegalTickStartOfPhaseStatus(FACTION_BLUE, &resRep) == 0);
        EXPECT(amelia->statusIndex == UNIT_STATUS_SLEEP && amelia->statusDuration == 4);
        EXPECT(LegalActBlueUnit(amelia, GRADO_CHAPTER_CH10, ch10Grp, ch10Rom, 2,
                                NULL, -1, -1, NULL, NULL, NULL, NULL,
                                &seized, &escaped, &shopVisits, &healsClaimed, &resRep) == 0);
        EXPECT(LegalActBlueUnit(elna, GRADO_CHAPTER_CH10, ch10Grp, ch10Rom, 2,
                                NULL, -1, -1, NULL, NULL, NULL, NULL,
                                &seized, &escaped, &shopVisits, &healsClaimed, &resRep) == 1);
        EXPECT(resRep.restoresExecuted == 1);
        EXPECT(amelia->statusIndex == UNIT_STATUS_NONE && amelia->statusDuration == 0);
        EXPECT(ITEM_USES(elna->items[restoreSlot]) == restoreUsesBefore - 1);
        EXPECT((elna->state & US_UNSELECTABLE) != 0);

        /* Step 3: Next turn — restored Amelia acts normally & can counterattack! */
        amelia->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        ComputeProductionBattleStats(weiss, 0, amelia, 1, &aBu, &dBu);
        EXPECT(dBu.canCounter == TRUE && dBu.weapon != 0);
        EXPECT(LegalActBlueUnit(amelia, GRADO_CHAPTER_CH10, ch10Grp, ch10Rom, 3,
                                NULL, -1, -1, NULL, NULL, NULL, NULL,
                                &seized, &escaped, &shopVisits, &healsClaimed, &resRep) == 1);
        EXPECT(resRep.playerPhaseActions == 2); /* 1 from Elna Restore + 1 from restored Amelia */
        EXPECT(resRep.rangeViolations == 0 && resRep.teleportViolations == 0 && resRep.doubleActionViolations == 0);

        /* Step 4: Full LegalSimRunChapter on CH-10 with live Weiss Sleep + Elna Restore clears cleanly! */
        ResetWorld(GRADO_CHAPTER_CH10, 0, 1);
        GradoCh10_InitOpeningState();
        LoadUnits(kRestoreSquad);
        weiss = GetUnitFromCharId(GRADO_CHAR_WEISS);
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        elna = GetUnitFromCharId(GRADO_CHAR_ELNA);
        EXPECT(weiss != NULL && amelia != NULL && elna != NULL);
        /* Place squad north of Weiss so Turn 1 Player Phase cannot 1-round Weiss before Turn 1 Enemy Phase,
         * forcing Weiss to fire Sleep and Elna to Restore during real LegalSimRunChapter! */
        amelia->xPos = 8; amelia->yPos = 4; amelia->maxHP = 40; amelia->curHP = 40; amelia->res = 0;
        if (amelia->ranks[ITYPE_LANCE] < WPN_EXP_D)
            amelia->ranks[ITYPE_LANCE] = WPN_EXP_D;
        GetUnitFromCharId(GRADO_CHAR_DUESSEL)->xPos = 7;
        GetUnitFromCharId(GRADO_CHAR_DUESSEL)->yPos = 3;
        GetUnitFromCharId(GRADO_CHAR_DUESSEL)->res = 0;
        GetUnitFromCharId(GRADO_CHAR_KNOLL)->xPos = 9;
        GetUnitFromCharId(GRADO_CHAR_KNOLL)->yPos = 3;
        elna->xPos = 8; elna->yPos = 2; elna->res = 20;
        weiss->xPos = 8; weiss->yPos = 9;
        InitRN(0x2468);
        EXPECT(LegalSimRunChapter(GRADO_CHAPTER_CH10, 15, &ch10Rep) == 1);
        EXPECT(ch10Rep.ok == 1);
        EXPECT(ch10Rep.enemyStaffCasts >= 1 && ch10Rep.enemyStatusStaffHits >= 1);
        EXPECT(ch10Rep.restoresExecuted >= 1);
        EXPECT(ch10Rep.teleportViolations == 0 && ch10Rep.doubleActionViolations == 0 && ch10Rep.rangeViolations == 0);

        sLegalTurnRestoreControlVerified = 1;
    }

    /* 7. Blocked-route negative controls (Review 6372207114 Finding 2):
     *    Seal the map with a solid wall of TERRAIN_WALL_REGULAR (impassable to EVERY class,
     *    including fliers!) separating all deployed blue units from the enemy/boss and run
     *    the EXACT SAME LegalSimRunChapter -> MUST FAIL without teleporting! */
    {
        struct LegalSimChapterReport blkCh00, blkFinal;
        int x, y;

        /* Control A: CH-00 sealed vertically at x = 8 (blocks the y = 9 corridor completely) */
        ResetWorld(CHAPTER_L_PROLOGUE, 0, 1);
        GradoCh00_InitOpeningState();
        for (y = 0; y < gBmMapSize.y; y++)
            sTestBmMapTerrainRows[y][8] = TERRAIN_WALL_REGULAR;
        InitRN(0x2468);
        EXPECT(LegalSimRunChapter(CHAPTER_L_PROLOGUE, 30, &blkCh00) == 0);
        EXPECT(blkCh00.ok == 0 && blkCh00.bossDefeated == 0);
        EXPECT(blkCh00.turns == 30);
        EXPECT(blkCh00.teleportViolations == 0 && blkCh00.doubleActionViolations == 0 && blkCh00.rangeViolations == 0);
        EXPECT(blkCh00.failReason != NULL && strcmp(blkCh00.failReason, "turn_limit_exceeded") == 0);
        sLegalTurnBlockedRouteControlsVerified++;

        /* Control B: CH-FINAL sealed horizontally at y = 7 (blocks BOTH ground & flying units from BOSS-DREAM!) */
        EXPECT(hasEndgameSnap == 1);
        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        for (x = 0; x < 62; x++)
            *GetUnit(FACTION_BLUE + 1 + x) = endgameBlueSnap[x];
        memcpy(sTestConvoyItems, endgameConvoySnap, sizeof(endgameConvoySnap));
        GradoChFinal_InitOpeningState();
        for (x = 0; x < gBmMapSize.x; x++)
            sTestBmMapTerrainRows[7][x] = TERRAIN_WALL_REGULAR;
        InitRN(0x2468);
        EXPECT(LegalSimRunChapter(GRADO_CHAPTER_CHFINAL, 45, &blkFinal) == 0);
        EXPECT(blkFinal.ok == 0 && blkFinal.bossDefeated == 0);
        EXPECT(blkFinal.turns == 45);
        EXPECT(blkFinal.teleportViolations == 0 && blkFinal.doubleActionViolations == 0 && blkFinal.rangeViolations == 0);
        EXPECT(blkFinal.failReason != NULL && strcmp(blkFinal.failReason, "turn_limit_exceeded") == 0);
        sLegalTurnBlockedRouteControlsVerified++;
    }

    EXPECT(sLegalTurnBlockedRouteControlsVerified == 2);
    sLegalTurnBlockedRouteRejected = 1;

    /* 8. CH-07 Ballista Threat, Range (3..10), Damage & Ammo Depletion Control (PR #551 Finding 4978223278):
     *    Prove real sGradoCh07Traps ballistae at (5,2) and (11,2) load with 5-use ITEM_BALLISTA_REGULAR,
     *    project threat across range 3..10 (0 at range 1 and range 11), fire uncounterable ballista shots
     *    via real BattleGenerateReal(BU_ISLOT_BALLISTA), decrement ammo 5 -> 0, and stop when exhausted! */
    {
        struct Unit * archer5 = NULL;
        struct Unit * amelia = NULL;
        struct LegalSimChapterReport bRep;
        int i, shots;

        ResetWorld(GRADO_CHAPTER_CH07, 0, 1);
        GradoCh07_InitOpeningState();
        EXPECT(GetBallistaItemAt(7, 2) == (ITEM_BALLISTA_REGULAR | (5 << 8)));
        EXPECT(GetBallistaItemAt(13, 2) == (ITEM_BALLISTA_REGULAR | (5 << 8)));
        EXPECT(GetBallistaItemAt(10, 2) == 0);

        for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
        {
            struct Unit * r = GetUnit(i);
            if (!LegalIsUnitOnMap(r))
                continue;
            if (r->xPos == 7 && r->yPos == 2 && (UNIT_CATTRIBUTES(r) & CA_BALLISTAE))
                archer5 = r;
            else
                r->state |= US_DEAD;
        }
        EXPECT(archer5 != NULL);

        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(amelia != NULL);
        for (i = FACTION_BLUE + 1; i < FACTION_GREEN; i++)
        {
            struct Unit * b = GetUnit(i);
            if (LegalIsUnitOnMap(b) && b != amelia)
                b->state |= US_DEAD;
        }
        amelia->maxHP = 60;
        amelia->curHP = 60;
        amelia->def = 4;
        amelia->spd = 4;
        amelia->lck = 4;

        /* Range controls: 3..10 threatened; range 1 (7,3) and range 11 (8,12) safe! */
        EXPECT(LegalEstimateEnemyThreatAt(amelia, 7, 5, NULL) > 0);
        EXPECT(LegalEstimateEnemyThreatAt(amelia, 7, 8, NULL) > 0);
        EXPECT(LegalEstimateEnemyThreatAt(amelia, 7, 12, NULL) > 0);
        EXPECT(LegalEstimateEnemyThreatAt(amelia, 7, 3, NULL) == 0);
        EXPECT(LegalEstimateEnemyThreatAt(amelia, 8, 12, NULL) == 0);

        amelia->xPos = 7;
        amelia->yPos = 8;
        InitRN(0x2468);
        for (shots = 1; shots <= 5; shots++)
        {
            archer5->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
            amelia->curHP = 60;
            memset(&bRep, 0, sizeof(bRep));
            EXPECT(LegalActEnemyUnit(archer5, &bRep) == 1);
            EXPECT(bRep.enemyBallistaShots == 1 && bRep.enemyPhaseCombats == 1);
            EXPECT(bRep.rangeViolations == 0 && bRep.teleportViolations == 0 && bRep.doubleActionViolations == 0);
            EXPECT(gBattleStats.range == 6);
            EXPECT(GetItemIndex(gBattleActor.weaponBefore) == ITEM_BALLISTA_REGULAR);
            EXPECT(!gBattleTarget.canCounter);
            if (shots < 5)
                EXPECT(GetBallistaItemAt(7, 2) == (ITEM_BALLISTA_REGULAR | ((5 - shots) << 8)));
            else
                EXPECT(GetBallistaItemAt(7, 2) == 0);
        }

        /* Exhausted ballista negative control: 0 ammo -> threat drops to 0 and archer cannot fire! */
        EXPECT(LegalEstimateEnemyThreatAt(amelia, 7, 8, NULL) == 0);
        archer5->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        memset(&bRep, 0, sizeof(bRep));
        EXPECT(LegalActEnemyUnit(archer5, &bRep) == 1);
        EXPECT(bRep.enemyBallistaShots == 0 && bRep.enemyPhaseCombats == 0);
        sLegalTurnBallistaControlVerified = 1;
    }

    /* Negative & positive controls for Prep donor item availability (IsUnitInCurrentRoster:
     * US_DEAD | US_BIT16 units cannot donate items into Supply or directly to fighters). */
    {
        int i, ci;
        struct Unit * fighter;
        struct Unit * donor;

        ResetWorld(GRADO_CHAPTER_CHFINAL, 0, 1);
        for (ci = 0; ci < 200; ci++)
            sTestConvoyItems[ci] = MakeNewItem(ITEM_SWORD_IRON); /* 200-slot Supply full, 0 medicine */

        fighter = GetUnit(FACTION_BLUE + 1);
        donor = GetUnit(FACTION_BLUE + 2);
        memset(fighter, 0, sizeof(*fighter));
        memset(donor, 0, sizeof(*donor));
        fighter->pCharacterData = &gCharacterData[GRADO_CHAR_DUESSEL];
        fighter->pClassData = &gClassData[CLASS_GREAT_KNIGHT];
        fighter->index = FACTION_BLUE + 1;
        fighter->maxHP = 45;
        fighter->curHP = 45;
        fighter->pow = 20;
        fighter->ranks[ITYPE_AXE] = WPN_EXP_A;
        fighter->items[0] = MakeNewItem(ITEM_AXE_SILVER);

        donor->pCharacterData = &gCharacterData[CHARACTER_EWAN];
        donor->pClassData = &gClassData[CLASS_PUPIL_T1];
        donor->index = FACTION_BLUE + 2;
        donor->maxHP = 18;
        donor->curHP = 18;
        donor->pow = 5;
        donor->items[0] = MakeNewItem(ITEM_VULNERARY);

        /* 1. Dead donor (US_DEAD): inaccessible medicine must NOT transfer. */
        donor->state = US_DEAD;
        LegalPrepEquipDeployedUnits(GRADO_CHAPTER_CHFINAL);
        EXPECT(GetItemIndex(donor->items[0]) == ITEM_VULNERARY);
        for (i = 0; i < UNIT_ITEM_COUNT; i++)
            EXPECT(!SimIsMedicineItemId(GetItemIndex(fighter->items[i])));

        /* 2. Departed donor (US_BIT16): inaccessible medicine must NOT transfer. */
        donor->state = US_BIT16;
        LegalPrepEquipDeployedUnits(GRADO_CHAPTER_CHFINAL);
        EXPECT(GetItemIndex(donor->items[0]) == ITEM_VULNERARY);
        for (i = 0; i < UNIT_ITEM_COUNT; i++)
            EXPECT(!SimIsMedicineItemId(GetItemIndex(fighter->items[i])));

        /* 3. Living benched roster ally (US_NOT_DEPLOYED) holding TWO adjacent Vulneraries:
         *    both transfer without compaction skipping the shifted second slot! */
        donor->items[0] = MakeNewItem(ITEM_VULNERARY);
        donor->items[1] = MakeNewItem(ITEM_VULNERARY);
        donor->state = US_NOT_DEPLOYED;
        LegalPrepEquipDeployedUnits(GRADO_CHAPTER_CHFINAL);
        EXPECT(donor->items[0] == 0 && donor->items[1] == 0);
        EXPECT(GetItemIndex(fighter->items[1]) == ITEM_VULNERARY);
        EXPECT(GetItemIndex(fighter->items[2]) == ITEM_VULNERARY);

        /* 4. Combat admissibility & finisher lookahead controls:
         *    - 4a: Intervening counterattack survival & wounded medicine-holder exclusion.
         *    - 4b: US_RESCUING carrier exclusion.
         *    - 4c: Sub-80% Hit 1-hit non-doubling attack (`remHp <= 0`) does NOT short-circuit
         *          `LegalCanReadyAllyFinishFoe` even with `allowTeamKill = 1` and no allies.
         *    - 4d: Distinct-healer tracking across 2-unit plan (1 shared healer rejected, 2
         *          distinct healers accepted, committed `firstActor` excluded as healer, and
         *          staff-capable finisher excluded when an ally is wounded). */
        ResetWorld(GRADO_CHAPTER_CH17, 0, 1);
        {
            struct Unit * attacker = GetUnit(FACTION_BLUE + 1);
            struct Unit * allyU = GetUnit(FACTION_BLUE + 2);
            struct Unit * foeU = GetUnit(FACTION_RED + 1);
            struct LegalAttackEval ev;
            int k;
            for (k = FACTION_BLUE + 1; k < FACTION_PURPLE; k++)
            {
                struct Unit * uClr = GetUnit(k);
                if (uClr != NULL)
                    memset(uClr, 0, sizeof(*uClr));
            }
            attacker->pCharacterData = &gCharacterData[GRADO_CHAR_CORMAG];
            attacker->pClassData = &gClassData[CLASS_WYVERN_LORD];
            attacker->index = FACTION_BLUE + 1;
            attacker->xPos = 8; attacker->yPos = 8;
            attacker->maxHP = 45; attacker->curHP = 10;
            attacker->pow = 6;  /* Iron Lance (7 Mt) + 6 Pow - 1 WTA = 12 Atk vs 7 Def = 5 dmg x2! */
            attacker->skl = 25; attacker->spd = 20; attacker->def = 8;
            attacker->ranks[ITYPE_LANCE] = WPN_EXP_A;
            attacker->items[0] = MakeNewItem(ITEM_LANCE_IRON);

            foeU->pCharacterData = &gCharacterData[GRADO_CHAR_PHANTOM_CAELLACH];
            foeU->pClassData = &gClassData[CLASS_HERO];
            foeU->index = FACTION_RED + 1;
            foeU->xPos = 8; foeU->yPos = 7;
            foeU->maxHP = 30; foeU->curHP = 9;
            foeU->pow = 8; /* Silver Axe (15 Mt) + 8 Pow + WTA(+1) = 24 Atk vs 8 Def = 16 counter! */
            foeU->skl = 20; foeU->spd = 10; foeU->def = 7;
            foeU->ranks[ITYPE_AXE] = WPN_EXP_A;
            foeU->items[0] = MakeNewItem(ITEM_AXE_SILVER);
            gBmMapUnit[8][8] = attacker->index;
            gBmMapUnit[7][8] = foeU->index;

            /* 4a: 10 HP fails intervening 16-damage counterattack; 30 HP survives and kills! */
            EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 9, 8, 8, 0, 1, 1, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 0);
            EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, 9, 9, 7, 0, 0ULL, 0ULL, NULL, 1, 0, NULL) == 0);
            attacker->curHP = 30;
            EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 9, 8, 8, 0, 1, 1, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 1);
            EXPECT(ev.kills == 1 && ev.threat == 0);
            EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, 9, 9, 7, 0, 0ULL, 0ULL, NULL, 1, 0, NULL) == 1);

            /* 4a-uses: 1-use vs 2-use doubling & Brave 1-use first-volley & IA_UNBREAKABLE controls:
             *          - Doubling 5x2 vs 9 HP: 1-use Iron Lance breaks after hit 1 (`!kills`, finisher == 0),
             *            whereas 2-use Iron Lance finishes (`kills == 1`, finisher == 1)!
             *          - Brave Lance (10 Mt, `pow = 3` -> 5 dmg/strike) on 10-HP attacker vs 9 HP:
             *            1-use caps Volley 1 to 1 strike (`5 < 9`, dies to 16 counter -> rejected == 0),
             *            whereas 2-use lands 2 strikes in Volley 1 (`10 >= 9`, `incoming == 0` -> accepted == 1)!
             *          - `IA_UNBREAKABLE` (`ITEM_DARK_NAGLFAR`, raw uses byte == 0): preserves 2 doubling strikes! */
            attacker->items[0] = ITEM_LANCE_IRON | (1u << 8);
            EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, 9, 9, 7, 0, 0ULL, 0ULL, NULL, 1, 0, NULL) == 0);
            /* At 30 HP, 1-use breaks after hit 1 (`!kills`), keeping 16 EP threat active (`14 <= 16` -> rejected == 0)! */
            EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 9, 8, 8, 0, 1, 0, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 0);
            EXPECT(ev.kills == 0);
            attacker->items[0] = ITEM_LANCE_IRON | (2u << 8);
            EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, 9, 9, 7, 0, 0ULL, 0ULL, NULL, 1, 0, NULL) == 1);
            EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 9, 8, 8, 0, 1, 0, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 1);
            EXPECT(ev.kills == 1);

            attacker->curHP = 10;
            attacker->pow = 3; /* Brave Lance (10 Mt) + 3 Pow - 1 WTA - 7 Def = 5 dmg per Brave strike! */
            attacker->spd = 10; /* non-doubling; relies solely on Brave Volley 1! */
            attacker->items[0] = ITEM_LANCE_BRAVE | (1u << 8);
            EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 9, 8, 8, 0, 1, 0, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 0);
            attacker->items[0] = ITEM_LANCE_BRAVE | (2u << 8);
            EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 9, 8, 8, 0, 1, 0, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 1);
            EXPECT(ev.kills == 1 && ev.incoming == 0);

            {
                /* Unbreakable Naglfar (25 Mt, raw uses byte == 0) vs Res 20 foe -> 5 dmg x2 == 10 >= 9! */
                int savedRes = foeU->res;
                attacker->pClassData = &gClassData[CLASS_DRUID];
                attacker->curHP = 30; attacker->pow = 0; attacker->spd = 28;
                attacker->ranks[ITYPE_DARK] = WPN_EXP_S;
                attacker->items[0] = MakeNewItem(ITEM_DARK_NAGLFAR);
                EXPECT((attacker->items[0] >> 8) == 0);
                foeU->res = 20;
                EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, 9, 9, 7, 0, 0ULL, 0ULL, NULL, 1, 0, NULL) == 1);
                foeU->res = (s8)savedRes;
                attacker->pClassData = &gClassData[CLASS_WYVERN_LORD];
                attacker->pow = 6; attacker->spd = 20;
                attacker->items[0] = MakeNewItem(ITEM_LANCE_IRON);
            }

            /* 4a-med: Wounded finisher holding medicine (15/30 HP < 55%) must be rejected! */
            attacker->maxHP = 30; attacker->curHP = 15;
            attacker->items[1] = MakeNewItem(ITEM_VULNERARY);
            EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, 4, 9, 7, 0, 0ULL, 0ULL, NULL, 1, 0, NULL) == 0);
            attacker->items[1] = 0;
            attacker->maxHP = 45; attacker->curHP = 30;

            /* 4b: US_RESCUING carrier exclusion. */
            attacker->state |= US_RESCUING;
            EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 9, 8, 8, 0, 1, 1, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 0);
            EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, 9, 9, 7, 0, 0ULL, 0ULL, NULL, 1, 0, NULL) == 0);
            attacker->state &= ~US_RESCUING;

            /* 4c: Non-doubling 10-damage attack against 9-HP foe at 70..79% Hit (`remFoeHp - totalDmg == -1`):
             *     with `allowTeamKill = 1` and NO allies on map, `remHp <= 0` must NOT short-circuit
             *     `LegalCanReadyAllyFinishFoe` (`LegalCanReadyAllyFinishFoe(..., -1, ...) == 0`),
             *     keeping `foeU`'s 16-damage EP threat active and rejecting the 20-HP attacker! */
            attacker->curHP = 20;
            attacker->pow = 11; /* 7 Mt + 11 Pow - 1 WTA = 17 Atk vs 7 Def = 10 dmg x1 (> 9 HP)! */
            attacker->spd = 10; /* non-doubling (hits == 1) */
            foeU->lck = 20;
            {
                int trySkl, foundMid = -1, foundHigh = -1;
                for (trySkl = 0; trySkl <= 30; trySkl++)
                {
                    struct BattleUnit chkA, chkT;
                    attacker->skl = (s8)trySkl;
                    ComputeProductionBattleStats(attacker, 0, foeU, 1, &chkA, &chkT);
                    if (foundMid < 0 && chkA.battleEffectiveHitRate >= 70 && chkA.battleEffectiveHitRate < 80)
                        foundMid = trySkl;
                    if (foundHigh < 0 && chkA.battleEffectiveHitRate >= 80)
                        foundHigh = trySkl;
                }
                EXPECT(foundMid >= 0 && foundHigh >= 0);
                attacker->skl = (s8)foundMid;
                EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, -1, 9, 7, 0, 0ULL, 0ULL, NULL, 1, 0, NULL) == 0);
                EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, 0, 9, 7, 0, 0ULL, 0ULL, NULL, 1, 0, NULL) == 0);
                /* Rejected with `allowTeamKill = 1` and NO allies on map! */
                EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 9, 8, 8, 0, 1, 1, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 0);
                EXPECT(ev.kills == 0);
                /* Also rejected as finisher at 4 remHp with 10 HP (`!kills` -> lethal 16 counter)! */
                attacker->curHP = 10;
                EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, 4, 9, 7, 0, 0ULL, 0ULL, NULL, 1, 0, NULL) == 0);
                attacker->curHP = 20;

                /* Raising Hit >= 80% sets ev.kills == 1, discounts foeU, and succeeds! */
                attacker->skl = (s8)foundHigh;
                EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 9, 8, 8, 0, 1, 1, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 1);
                EXPECT(ev.kills == 1 && ev.threat == 0);
            }

            /* 4d: Post-kill extra-enemy threat & healer reuse / committed-attacker-as-healer controls:
             *     1) Shared healer case: `chipper` (32/45 HP) chips 20-HP `foeU` for 12 dmg and needs
             *        single healer `Natasha` (`healsAlreadyClaimed == 0`), while `finisher` (`allyU`,
             *        44/45 HP) finishing the remaining 8 HP ALSO faces lethal `extraFoe` Aura (44 dmg)
             *        and would need that same healer -> `LegalCanReadyAllyFinishFoe` rejects heal-dependent
             *        finishers (`== 0`), so `chipper`'s attack is rejected (`== 0`) instead of double-claiming `Natasha`!
             *     2) Committed `firstActor` as healer case: `chipper` (`Saleh` with Tome + Mend) is the
             *        ONLY staff user on the map; `finisher` needing healing to survive `extraFoe` MUST NOT
             *        count committed attacker `chipper` as a healer (`LegalCanReadyAllyFinishFoe == 0`,
             *        and `chipper`'s attack is rejected when `foeU` + `extraFoe` exceed `chipper->curHP`)!
             *     3) Symmetric reverse: staff-capable `Saleh` is excluded from `LegalCanReadyAllyFinishFoe`! */
            {
                struct Unit * extraFoe = GetUnit(FACTION_RED + 2);
                struct Unit * healerU = GetUnit(FACTION_BLUE + 3);
                struct LegalBoundHeal bhTest;
                memset(extraFoe, 0, sizeof(*extraFoe));
                memset(healerU, 0, sizeof(*healerU));
                foeU->lck = 0;
                foeU->curHP = 20; foeU->maxHP = 60;
                foeU->pow = 0; /* 15 Mt + 1 WTA - 12 Def = 4 counter/EP dmg */
                foeU->ai1 = AI_A_03;
                foeU->ai2 = AI_B_03;

                extraFoe->pCharacterData = &gCharacterData[GRADO_CHAR_PHANTOM_RIEV];
                extraFoe->pClassData = &gClassData[CLASS_SAGE];
                extraFoe->index = FACTION_RED + 2;
                extraFoe->xPos = 7; extraFoe->yPos = 6;
                extraFoe->maxHP = 40; extraFoe->curHP = 40;
                extraFoe->pow = 30; /* Elfire (10 Mt, 0 Crit) + 30 Mag = exact 40 Mag EP threat! */
                extraFoe->skl = 10; extraFoe->spd = 10;
                extraFoe->ai1 = AI_A_03;
                extraFoe->ai2 = AI_B_03;
                extraFoe->ranks[ITYPE_ANIMA] = WPN_EXP_A;
                extraFoe->items[0] = MakeNewItem(ITEM_ANIMA_ELFIRE);
                {
                    int tx, ty;
                    for (ty = 5; ty <= 10; ty++)
                        for (tx = 5; tx <= 10; tx++)
                            gBmMapTerrain[ty][tx] = TERRAIN_FLOOR_REGULAR;
                }
                gBmMapUnit[6][7] = extraFoe->index;
                /* Wall off (8,8) and (9,7) so (8,6) and (7,7) are the only melee squares around foeU (8,7),
                 * both within stationary extraFoe (7,6) range 1..2! */
                gBmMapTerrain[8][8] = TERRAIN_WALL_REGULAR;
                gBmMapTerrain[7][9] = TERRAIN_WALL_REGULAR;

                /* Chipper (`attacker`, Cormag at (8,6)) deals 12 dmg to 20/60-HP foeU (leaving 8 remHp). */
                gBmMapUnit[8][8] = 0;
                attacker->xPos = 8; attacker->yPos = 6;
                attacker->maxHP = 44; attacker->curHP = 40;
                attacker->pow = 13; /* 7 Mt + 13 Pow - 1 WTA - 7 Def = 12 dmg x1 */
                attacker->skl = 25; attacker->spd = 10; attacker->def = 12; attacker->res = 0;
                attacker->items[0] = MakeNewItem(ITEM_LANCE_IRON);
                attacker->items[1] = 0;
                gBmMapUnit[6][8] = attacker->index;

                /* Finisher (`allyU`, Duessel at (7,7), 40/55 HP) can kill 8 remHp in 1 hit, but has Res 0 ->
                 * takes 40 EP dmg from extraFoe Aura (`postCombatHp = 40 <= 40 threat`, needs heal!). */
                allyU->pCharacterData = &gCharacterData[GRADO_CHAR_DUESSEL];
                allyU->pClassData = &gClassData[CLASS_GREAT_KNIGHT];
                allyU->index = FACTION_BLUE + 2;
                allyU->xPos = 7; allyU->yPos = 7;
                allyU->maxHP = 55; allyU->curHP = 40;
                allyU->pow = 15; allyU->skl = 25; allyU->spd = 15; allyU->def = 16; allyU->res = 0;
                allyU->ranks[ITYPE_AXE] = WPN_EXP_A;
                allyU->items[0] = MakeNewItem(ITEM_AXE_SILVER);
                gBmMapUnit[7][7] = allyU->index;

                /* Single healer Natasha at safe tile (7,9) outside stationary extraFoe (7,6) range 2. */
                healerU->pCharacterData = &gCharacterData[GRADO_CHAR_NATASHA];
                healerU->pClassData = &gClassData[CLASS_BISHOP_F];
                healerU->index = FACTION_BLUE + 3;
                healerU->xPos = 7; healerU->yPos = 9;
                healerU->maxHP = 30; healerU->curHP = 30;
                healerU->pow = 15;
                healerU->ranks[ITYPE_STAFF] = WPN_EXP_A;
                healerU->items[0] = MakeNewItem(ITEM_STAFF_PHYSIC);
                gBmMapUnit[9][7] = healerU->index;

                /* Prove Natasha IS safely in range of BOTH (8,6) and (7,7) individually (`> 0`). */
                EXPECT(LegalPickSameTurnHealAt(attacker, 8, 6, 0ULL, NULL, NULL, -1, -1, -1, -1, &bhTest) > 0);
                EXPECT(bhTest.valid == 1 && bhTest.healer == healerU && bhTest.target == attacker);
                EXPECT(LegalPickSameTurnHealAt(allyU, 7, 7, 0ULL, NULL, NULL, -1, -1, -1, -1, NULL) > 0);

                /* Case 1 (shared healer): BOTH chipper (`attacker`, 40/44 HP -> 36 post-counter vs 40 Elfire)
                 * and finisher (`allyU`, 40/55 HP vs 40 Elfire) need Natasha's single Physic ->
                 * `LegalCanReadyAllyFinishFoe(..., firstBoundHeal = &bhTest)` rejects `allyU` (`== 0`),
                 * and `LegalEvaluateAttackAdmissible` rejects `attacker` (`== 0`), whereas adding a
                 * SECOND distinct healer (`healer2`) flips `LegalEvaluateAttackAdmissible` to `1`! */
                EXPECT(LegalCanReadyAllyFinishFoe(attacker, GRADO_CHAPTER_CH17, foeU, 8, 8, 6, 1, 0ULL, 0ULL, &bhTest, 0, 1, NULL) == 0);
                EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 20, 8, 6, 0, 1, 1, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 0, 0, NULL, &ev) == 0);
                {
                    struct Unit * healer2 = GetUnit(FACTION_BLUE + 4);
                    memset(healer2, 0, sizeof(*healer2));
                    healer2->pCharacterData = &gCharacterData[GRADO_CHAR_LARACHEL];
                    healer2->pClassData = &gClassData[CLASS_VALKYRIE];
                    healer2->index = FACTION_BLUE + 4;
                    healer2->xPos = 6; healer2->yPos = 9;
                    healer2->maxHP = 30; healer2->curHP = 30;
                    healer2->pow = 15;
                    healer2->ranks[ITYPE_STAFF] = WPN_EXP_A;
                    healer2->items[0] = MakeNewItem(ITEM_STAFF_PHYSIC);
                    gBmMapUnit[9][6] = healer2->index;
                    EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 20, 8, 6, 0, 1, 1, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 0, 0, NULL, &ev) == 1);
                    EXPECT(ev.usedHeal == 1 && ev.boundHeal.valid == 1);
                    gBmMapUnit[9][6] = 0;
                    memset(healer2, 0, sizeof(*healer2));
                }

                /* Case 2 (committed firstActor as healer): remove Natasha, make `attacker` (`Saleh`)
                 * hold Fire + Physic as the ONLY staff user on the map -> `allyU` (40/55 HP needing
                 * heal against 40 Elfire) MUST NOT count committed attacker `Saleh` as a healer! */
                gBmMapUnit[9][7] = 0;
                memset(healerU, 0, sizeof(*healerU));
                attacker->pCharacterData = &gCharacterData[GRADO_CHAR_SALEH];
                attacker->pClassData = &gClassData[CLASS_SAGE];
                attacker->curHP = 42; attacker->maxHP = 45;
                attacker->pow = 10; attacker->skl = 25; attacker->spd = 10; attacker->def = 12; attacker->res = 0;
                attacker->ranks[ITYPE_ANIMA] = WPN_EXP_A;
                attacker->ranks[ITYPE_STAFF] = WPN_EXP_A;
                attacker->items[0] = MakeNewItem(ITEM_ANIMA_FIRE);
                attacker->items[1] = MakeNewItem(ITEM_STAFF_PHYSIC);
                EXPECT(LegalCanReadyAllyFinishFoe(attacker, GRADO_CHAPTER_CH17, foeU, 8, 8, 6, 1, 0ULL, 0ULL, NULL, 0, 0, NULL) == 0);
                /* And `attacker` chipping from (8,6) where foeU (3) + extraFoe (40) = 43 >= 42 HP is rejected! */
                EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 20, 8, 6, 0, 1, 1, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 0, 0, NULL, &ev) == 0);
                /* And staff-capable Saleh is excluded from finisher lookahead when an ally is wounded! */
                attacker->pow = 25; attacker->curHP = 45; attacker->res = 20;
                EXPECT(LegalCanReadyAllyFinishFoe(allyU, GRADO_CHAPTER_CH17, foeU, 8, 7, 7, 1, 0ULL, 0ULL, NULL, 0, 0, NULL) == 0);

                /* Positive control: once `allyU` has 45 HP (> 40 Elfire threat with zero heal needed!),
                 * `LegalCanReadyAllyFinishFoe` returns 1! */
                allyU->curHP = 45;
                EXPECT(LegalCanReadyAllyFinishFoe(attacker, GRADO_CHAPTER_CH17, foeU, 8, 8, 6, 0, 0ULL, 0ULL, NULL, 0, 0, NULL) == 1);

                /* 4e: Nosferatu (`WPN_EFFECT_HPDRAIN`) counterattack healing control: */
                foeU->pClassData = &gClassData[CLASS_DRUID];
                foeU->maxHP = 30; foeU->curHP = 20;
                foeU->pow = 6;  /* Nosferatu (10 Mt) + 6 Mag - 10 Res = 6 drained HP! */
                foeU->skl = 20; foeU->spd = 18; foeU->def = 7; foeU->res = 10;
                foeU->ranks[ITYPE_DARK] = WPN_EXP_A;
                foeU->items[0] = MakeNewItem(ITEM_DARK_NOSFERATU);

                extraFoe->pow = 10; /* Elfire (10 Mt) + 10 Mag - 10 Res = 10 EP dmg! */

                attacker->pCharacterData = &gCharacterData[GRADO_CHAR_CORMAG];
                attacker->pClassData = &gClassData[CLASS_WYVERN_LORD];
                attacker->maxHP = 45; attacker->curHP = 18; /* 18 - 6 counter = 12 > 10 (if foeU dies), <= 16 (if foeU lives)! */
                attacker->pow = 12; /* Iron Lance (7 Mt) + 12 Pow - 7 Def = 12 chip dmg (1 hit)! */
                attacker->skl = 25; attacker->spd = 10; attacker->def = 12; attacker->res = 10;
                attacker->items[0] = MakeNewItem(ITEM_LANCE_IRON);
                attacker->items[1] = 0;

                allyU->curHP = 45; allyU->maxHP = 55;
                allyU->pow = 0; /* Silver Axe (15 Mt) + 0 Pow - 7 Def = 8 dmg (1 hit)! */
                allyU->spd = 10; allyU->res = 15;
                allyU->items[0] = MakeNewItem(ITEM_AXE_SILVER);
                /* 8-damage finisher fails against 20 - 12 + 6 = 14 post-drain HP! */
                EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 20, 8, 6, 0, 1, 1, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 0);

                /* Raising `allyU` Pow to 6 (`15 + 6 - 7 = 14 >= 14` post-drain HP!) succeeds! */
                allyU->pow = 6;
                EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 20, 8, 6, 0, 1, 1, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 1);

                /* Single-actor doubling (`5x2` vs 9 HP Nosferatu draining 6 -> `9 - 5 + 6 - 5 = 5 > 0`): `ev.kills == 0`! */
                attacker->curHP = 40; attacker->pow = 5; attacker->spd = 25;
                EXPECT(LegalEvaluateAttackAdmissible(attacker, GRADO_CHAPTER_CH17, foeU, 9, 8, 6, 0, 1, 0, 0ULL, 0ULL, NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 1);
                EXPECT(ev.kills == 0);

                /* 4f: Competing-target & shared-finisher regressions (`discussion_r5024925751`): */
                {
                    struct Unit * compFoe = GetUnit(FACTION_RED + 3);
                    struct Unit * ally2 = GetUnit(FACTION_BLUE + 4);
                    struct LegalBoundFinisher plan1, plan2;
                    u64 reservedMask = 0ULL;
                    memset(compFoe, 0, sizeof(*compFoe));
                    memset(ally2, 0, sizeof(*ally2));

                    attacker->curHP = 18; attacker->pow = 12; attacker->spd = 10;
                    allyU->pow = 6; allyU->spd = 10;

                    compFoe->pCharacterData = &gCharacterData[GRADO_CHAR_PHANTOM_VALTER];
                    compFoe->pClassData = &gClassData[CLASS_MAGE];
                    compFoe->index = FACTION_RED + 3;
                    compFoe->xPos = 6; compFoe->yPos = 7;
                    compFoe->maxHP = 40; compFoe->curHP = 5; /* wounded + 0 Def -> huge 21*2=42 dmg ORKO score! */
                    compFoe->pow = 0; compFoe->skl = 5; compFoe->spd = 0; compFoe->def = 0; compFoe->res = 0;
                    compFoe->ai1 = AI_A_03;
                    compFoe->ai2 = AI_B_03;
                    gBmMapUnit[7][6] = compFoe->index;

                    /* Competing target `compFoe` outscores finishing `foeU` -> rejected (`== 0`)! */
                    EXPECT(LegalEvaluateAttackAdmissible(
                               attacker, GRADO_CHAPTER_CH17, foeU, 20, 8, 6, 0, 1, 1, 0ULL, 0ULL,
                               NULL, NULL, -1, -1, -1, -1, 1, 0, &plan1, &ev) == 0);
                    EXPECT(plan1.valid == 0);

                    /* Remove `compFoe`: `foeU` is now `allyU`'s top target -> accepted & bound (`plan1.valid == 1`)! */
                    gBmMapUnit[7][6] = 0;
                    memset(compFoe, 0, sizeof(*compFoe));
                    EXPECT(LegalEvaluateAttackAdmissible(
                               attacker, GRADO_CHAPTER_CH17, foeU, 20, 8, 6, 0, 1, 1, 0ULL, 0ULL,
                               NULL, NULL, -1, -1, -1, -1, 1, 0, &plan1, &ev) == 1);
                    EXPECT(plan1.valid == 1 && plan1.ally == allyU && plan1.foe == foeU);

                    /* Shared finisher: reserve `allyU`'s bit -> a second chip cannot share `allyU` (`== 0`)! */
                    reservedMask |= (1ULL << (allyU->index - (FACTION_BLUE + 1)));
                    EXPECT(LegalEvaluateAttackAdmissible(
                               attacker, GRADO_CHAPTER_CH17, foeU, 20, 8, 6, 0, 1, 1, reservedMask, 0ULL,
                               NULL, NULL, -1, -1, -1, -1, 1, 0, &plan2, &ev) == 0);
                    EXPECT(plan2.valid == 0);

                    /* Distinct unreserved second finisher `ally2` at `(7, 8)` stepping to `(8, 8)` succeeds! */
                    gBmMapTerrain[8][8] = TERRAIN_FLOOR_REGULAR;
                    ally2->pCharacterData = &gCharacterData[GRADO_CHAR_DOZLA];
                    ally2->pClassData = &gClassData[CLASS_BERSERKER];
                    ally2->index = FACTION_BLUE + 4;
                    ally2->xPos = 7; ally2->yPos = 8;
                    ally2->maxHP = 55; ally2->curHP = 50;
                    ally2->pow = 10; ally2->skl = 25; ally2->spd = 10; ally2->def = 15; ally2->res = 15;
                    ally2->ranks[ITYPE_AXE] = WPN_EXP_A;
                    ally2->items[0] = MakeNewItem(ITEM_AXE_SILVER);
                    gBmMapUnit[8][7] = ally2->index;
                    EXPECT(LegalEvaluateAttackAdmissible(
                               attacker, GRADO_CHAPTER_CH17, foeU, 20, 8, 6, 0, 1, 1, reservedMask, 0ULL,
                               NULL, NULL, -1, -1, -1, -1, 1, 0, &plan2, &ev) == 1);
                    EXPECT(plan2.valid == 1 && plan2.ally == ally2 && plan2.foe == foeU);

                    /* 4g (`discussion_r5025260851`): Counter-strike loop stops once `curMyHp <= 0`!
                     *     10-HP `attacker` vs doubling 15-dmg `foeU` (`d1Strikes = 1, d2Strikes = 1`):
                     *     hit 1 drops `curMyHp` to `0`, so `d2Strikes` MUST NOT accumulate `15 + 15 = 30`! */
                    {
                        attacker->curHP = 10; attacker->spd = 5; attacker->res = 10;
                        foeU->curHP = 30; foeU->pow = 15; foeU->spd = 25; /* 10 Mt + 15 Mag - 10 Res = 15x2! */
                        EXPECT(LegalEvaluateAttackAdmissible(
                                   attacker, GRADO_CHAPTER_CH17, foeU, 30, 8, 6, 0, 1, 0, 0ULL, 0ULL,
                                   NULL, NULL, -1, -1, -1, -1, 1, 0, NULL, &ev) == 0);
                        EXPECT(ev.incoming == 15);
                    }

                    /* 4h (`discussion_r5025260759`): Exact bound-healer + bound-target execution!
                     *     Place critically wounded `decoy` (`1/55 HP`, missing 54 HP!) right next to
                     *     healer `healerU` (`Natasha` at `(7,9)`), while `attacker` (`44/44 HP` -> takes
                     *     22 counter to `22/44 HP` vs 22 EP threat from 60-maxHP boss `foeU`) attacks
                     *     `foeU` and claims `boundHeal`!
                     *     Generic healer scoring would heal `decoy` (`54 > 22`), leaving `attacker` to die;
                     *     `LegalActBlueUnit` + `LegalExecuteBoundHeal` MUST heal `attacker` directly! */
                    {
                        struct Unit * decoy = ally2;
                        struct LegalBoundFinisher outFin;
                        struct LegalBoundHeal outBh;
                        struct LegalSimChapterReport bhRep;
                        u64 rFin = 0ULL, rHeal = 0ULL;
                        int sz = 0, esc = 0, shp = 3, hClaim = 0;
                        memset(&bhRep, 0, sizeof(bhRep));
                        SetFlag(EVFLAG_TMP(11));

                        gBmMapUnit[6][7] = 0;
                        memset(extraFoe, 0, sizeof(*extraFoe));

                        gBmMapUnit[8][7] = 0;
                        decoy->xPos = 6; decoy->yPos = 9;
                        decoy->maxHP = 55; decoy->curHP = 1; /* missing 54 HP right beside Natasha! */
                        decoy->state = US_UNSELECTABLE;
                        gBmMapUnit[9][6] = decoy->index;

                        allyU->state = US_UNSELECTABLE; /* no finisher; `attacker` survives via bound heal! */

                        memset(healerU, 0, sizeof(*healerU));
                        healerU->pCharacterData = &gCharacterData[GRADO_CHAR_NATASHA];
                        healerU->pClassData = &gClassData[CLASS_BISHOP_F];
                        healerU->index = FACTION_BLUE + 3;
                        healerU->xPos = 7; healerU->yPos = 9;
                        healerU->maxHP = 30; healerU->curHP = 30;
                        healerU->pow = 15;
                        healerU->ranks[ITYPE_STAFF] = WPN_EXP_A;
                        healerU->items[0] = MakeNewItem(ITEM_STAFF_PHYSIC);
                        gBmMapUnit[9][7] = healerU->index;

                        foeU->pClassData = &gClassData[CLASS_SAGE];
                        foeU->maxHP = 60; foeU->curHP = 50;
                        foeU->pow = 22; foeU->skl = 30; foeU->spd = 10; /* Elfire (85 Hit + 60 Skl = 145 vs 35 Avo = 100% Hit, 0% Crit, 22 dmg)! */
                        foeU->ranks[ITYPE_ANIMA] = WPN_EXP_A;
                        foeU->items[0] = MakeNewItem(ITEM_ANIMA_ELFIRE);

                        attacker->maxHP = 44; attacker->curHP = 44; /* 44 - 22 = 22 <= 22 threat -> needs heal! */
                        attacker->pow = 12; attacker->skl = 30; attacker->spd = 10; attacker->lck = 15; attacker->res = 10;
                        attacker->state = 0;
                        InitRN(1);

                        EXPECT(LegalActBlueUnit(
                                   attacker, GRADO_CHAPTER_CH17, NULL,
                                   GetROMChapterStruct(GRADO_CHAPTER_CH17), 1, NULL, -1, -1,
                                   &rFin, &rHeal, &outFin, &outBh, &sz, &esc, &shp, &hClaim, &bhRep) == 1);
                        EXPECT(attacker->curHP == 22); /* real deterministic counterattack reduced HP 44 -> 22! */
                        EXPECT(outBh.valid == 1 && outBh.healer == healerU && outBh.target == attacker);
                        EXPECT(LegalExecuteBoundHeal(&outBh, &bhRep) == 1);
                        EXPECT(attacker->curHP == 44); /* healed to 44 > 22 threat! */
                        EXPECT(decoy->curHP == 1);     /* decoy did NOT steal the bound heal! */
                        EXPECT((healerU->state & US_UNSELECTABLE) != 0);
                    }

                    /* 4i (`discussion_r5025637310`): Last-use Silver Lance + backup Tomahawk regression!
                     *     `foeU` (`CLASS_GREAT_KNIGHT` at `(8,7)`, `def = 10`, `21 HP`) holds:
                     *       - slot 0: `1-use ITEM_LANCE_SILVER` (or `2-use` positive control)
                     *       - slot 1: `ITEM_AXE_TOMAHAWK` (`range 1..2`, Axe!)
                     *     `attacker` (`18/45 HP` at `(8,6)`, surviving `10` `extraFoe` EP ONLY if `foeU` dies)
                     *     chips `foeU` for `12` dmg (`21 -> 9 remHp`) and takes `1` counter strike (`6` dmg),
                     *     which BREAKS a `1-use` Silver Lance and equips `Tomahawk`!
                     *     `allyU` (`Axe` finisher at `(7,7)` with `ITEM_AXE_IRON` `8 Mt`, `pow = 10`, non-doubling)
                     *     deals `10 + 8 + 1 (WTA vs Lance) - 10 = 9` dmg (`kills 9 remHp`!) if Silver Lance stays
                     *     equipped (`2-use -> 1-use`), vs `10 + 8 + 0 (neutral vs Tomahawk) - 10 = 8 < 9` (`!kills`)
                     *     once Silver Lance breaks! */
                    {
                        struct LegalBoundFinisher brkPlan;
                        memset(healerU, 0, sizeof(*healerU));
                        gBmMapUnit[9][7] = 0;
                        memset(ally2, 0, sizeof(*ally2));
                        gBmMapUnit[9][6] = 0;

                        extraFoe->pCharacterData = &gCharacterData[GRADO_CHAR_PHANTOM_RIEV];
                        extraFoe->pClassData = &gClassData[CLASS_SAGE];
                        extraFoe->index = FACTION_RED + 2;
                        extraFoe->xPos = 7; extraFoe->yPos = 6;
                        extraFoe->maxHP = 40; extraFoe->curHP = 40;
                        extraFoe->pow = 10; /* Elfire (10 Mt) + 10 Mag - 10 Res = 10 EP dmg! */
                        extraFoe->skl = 10; extraFoe->spd = 10;
                        extraFoe->ai1 = AI_A_03;
                        extraFoe->ai2 = AI_B_03;
                        extraFoe->ranks[ITYPE_ANIMA] = WPN_EXP_A;
                        extraFoe->items[0] = MakeNewItem(ITEM_ANIMA_ELFIRE);
                        gBmMapUnit[6][7] = extraFoe->index;

                        foeU->pCharacterData = &gCharacterData[GRADO_CHAR_PHANTOM_CAELLACH];
                        foeU->pClassData = &gClassData[CLASS_GREAT_KNIGHT];
                        foeU->maxHP = 40; foeU->curHP = 21;
                        foeU->pow = 4; /* Silver Lance (14 Mt) + 4 Pow = 18 Atk vs 12 Def = 6 counter! */
                        foeU->skl = 20; foeU->spd = 14; foeU->def = 10; foeU->res = 10;
                        foeU->ranks[ITYPE_LANCE] = WPN_EXP_A;
                        foeU->ranks[ITYPE_AXE] = WPN_EXP_A;
                        foeU->items[0] = ITEM_LANCE_SILVER | (1u << 8);
                        foeU->items[1] = MakeNewItem(ITEM_AXE_TOMAHAWK);

                        attacker->xPos = 8; attacker->yPos = 6;
                        attacker->maxHP = 45; attacker->curHP = 18; /* 18 - 6 = 12 > 10 (if foeU dies), <= 16! */
                        attacker->pow = 15; /* Iron Lance (7 Mt) + 15 Pow - 10 Def = 12 chip (`21 -> 9`)! */
                        attacker->skl = 30; attacker->spd = 14; attacker->lck = 30;
                        attacker->def = 12; attacker->res = 10;
                        attacker->state = 0;
                        attacker->items[0] = MakeNewItem(ITEM_LANCE_IRON);
                        attacker->items[1] = 0;
                        gBmMapUnit[6][8] = attacker->index;

                        allyU->xPos = 7; allyU->yPos = 7;
                        allyU->maxHP = 55; allyU->curHP = 55;
                        allyU->pow = 10; /* Iron Axe (8 Mt) + 10 Pow + WTA(+1 vs Lance / 0 vs Axe) - 10 Def = 9 vs 8! */
                        allyU->skl = 30; allyU->spd = 10; allyU->lck = 30;
                        allyU->def = 18; allyU->res = 20;
                        allyU->state = 0;
                        allyU->items[0] = MakeNewItem(ITEM_AXE_IRON);
                        gBmMapUnit[7][7] = allyU->index;

                        /* Negative control: 1-use Silver Lance breaks -> Tomahawk equips -> 8 < 9 -> REJECTED! */
                        EXPECT(LegalEvaluateAttackAdmissible(
                                   attacker, GRADO_CHAPTER_CH17, foeU, 21, 8, 6, 0, 1, 1, 0ULL, 0ULL,
                                   NULL, NULL, -1, -1, -1, -1, 1, 0, &brkPlan, &ev) == 0);
                        EXPECT(brkPlan.valid == 0);
                        /* Verify `foeU->items[0]` was restored intact! */
                        EXPECT(foeU->items[0] == (ITEM_LANCE_SILVER | (1u << 8)));

                        /* Positive control: 2-use Silver Lance stays equipped (`1` use left) -> 9 >= 9 -> ACCEPTED! */
                        foeU->items[0] = ITEM_LANCE_SILVER | (2u << 8);
                        EXPECT(LegalEvaluateAttackAdmissible(
                                   attacker, GRADO_CHAPTER_CH17, foeU, 21, 8, 6, 0, 1, 1, 0ULL, 0ULL,
                                   NULL, NULL, -1, -1, -1, -1, 1, 0, &brkPlan, &ev) == 1);
                        EXPECT(brkPlan.valid == 1 && brkPlan.ally == allyU && brkPlan.foe == foeU);
                        EXPECT(foeU->items[0] == (ITEM_LANCE_SILVER | (2u << 8)));

                        /* 4j (`discussion_r5025637386`): Unreachable-Restore pre-pass follow-up execution!
                         *     `attacker` (`Saleh` with `Elfire` + `Restore`) cannot reach slept `sleepAlly`
                         *     at `(5,10)`, falls through to combat in `LegalRunUnitWithFollowUps` (the exact
                         *     Restore pre-pass helper!), chips `foeU` (`21 -> 9 HP`), and MUST immediately
                         *     execute `allyU`'s bound finish so `foeU` dies (`curHP == 0`) on the same call! */
                        {
                            struct LegalSimChapterReport restRep;
                            u64 rf = 0ULL, rh = 0ULL;
                            int sz = 0, esc = 0, shp = 3, hCl = 1;
                            memset(&restRep, 0, sizeof(restRep));

                            ally2->pCharacterData = &gCharacterData[GRADO_CHAR_DOZLA];
                            ally2->pClassData = &gClassData[CLASS_BERSERKER];
                            ally2->index = FACTION_BLUE + 4;
                            ally2->xPos = 0; ally2->yPos = 0; /* out of Restore range! */
                            ally2->maxHP = 45; ally2->curHP = 45;
                            ally2->statusIndex = UNIT_STATUS_SLEEP;
                            ally2->statusDuration = 3;

                            attacker->pCharacterData = &gCharacterData[GRADO_CHAR_SALEH];
                            attacker->pClassData = &gClassData[CLASS_SAGE];
                            attacker->curHP = 18; attacker->maxHP = 45;
                            attacker->pow = 12; /* Elfire (10 Mt) + 12 Mag - 10 Res = 12 chip (`21 -> 9`)! */
                            attacker->skl = 30; attacker->spd = 14; attacker->lck = 30;
                            attacker->def = 12; attacker->res = 10;
                            attacker->ranks[ITYPE_ANIMA] = WPN_EXP_A;
                            attacker->ranks[ITYPE_STAFF] = WPN_EXP_A;
                            attacker->items[0] = MakeNewItem(ITEM_ANIMA_ELFIRE);
                            attacker->items[1] = MakeNewItem(ITEM_STAFF_RESTORE);
                            attacker->state = 0;

                            allyU->pow = 12; /* plenty to finish 9 HP! */
                            allyU->state = 0;
                            foeU->curHP = 21;
                            foeU->items[0] = ITEM_LANCE_SILVER | (5u << 8);
                            InitRN(1);

                            EXPECT(LegalRunUnitWithFollowUps(
                                       attacker, GRADO_CHAPTER_CH17, NULL,
                                       GetROMChapterStruct(GRADO_CHAPTER_CH17), 1,
                                       &rf, &rh, &sz, &esc, &shp, &hCl, &restRep) == 1);
                            EXPECT((attacker->state & US_UNSELECTABLE) != 0);
                            EXPECT((allyU->state & US_UNSELECTABLE) != 0); /* bound finisher EXECUTED! */
                            EXPECT(!LegalIsUnitOnMap(foeU) || foeU->curHP == 0);
                        }
                    }
                }
            }
        }
    }

    /* Out-of-bounds AREA dispatch negative control (#707): CH-09 RetakeDepot AREA is (10,1)-(17,2);
     * pre-expansion (8,2) MUST be rejected without setting GRADO_FLAG_CH09_DEPOT or awarding Restore,
     * while in-bounds (11,2) dispatches cleanly! */
    {
        const struct ChapterEventGroup * ch09Grp = GetChapterEventDataPointer(GRADO_CHAPTER_CH09);
        struct Unit * am;
        u16 depotVal = 0;
        int ax1 = -1, ay1 = -1, ax2 = -1, ay2 = -1;
        ResetWorld(GRADO_CHAPTER_CH09, 0, 1);
        GradoCh09_InitOpeningState();
        am = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        EXPECT(am != NULL && ch09Grp != NULL);
        EXPECT(LegalFindFirstAreaBounds(ch09Grp, &ax1, &ay1, &ax2, &ay2) == 1);
        EXPECT(ax1 == 10 && ay1 == 1 && ax2 == 17 && ay2 == 2);
        gActiveUnit = am;
        EXPECT(LegalDispatchAreaEventAt(ch09Grp, 8, 2) == 0);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &depotVal) != GRADO_STATE_VALUE_VALID || depotVal == 0);
        EXPECT(LegalDispatchAreaEventAt(ch09Grp, 11, 2) == 1);
        EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &depotVal) == GRADO_STATE_VALUE_VALID && depotVal == 1);
    }

    /* Range-guard { AI_A_00, AI_B_03 } vs Stationary { AI_A_03, AI_B_03 } (#724):
     *   - { AI_A_00, AI_B_03 } projects mov + weapon range threat and moves to attack when target is in reach,
     *     while holding its tile when target is out of reach.
     *   - { AI_A_03, AI_B_03 } projects 0 movement threat and never leaves its tile even when target is in mov + range. */
    {
        struct Unit * am;
        struct Unit * rg;
        struct LegalSimChapterReport rgRep;
        int gx, gy;
        ResetWorld(GRADO_CHAPTER_CH09, 0, 1);
        gBmMapSize.x = 16;
        gBmMapSize.y = 12;
        for (gy = 0; gy < 12; gy++)
            for (gx = 0; gx < 16; gx++) {
                gBmMapTerrain[gy][gx] = TERRAIN_PLAINS;
                gBmMapUnit[gy][gx] = 0;
            }
        memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
        memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
        memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
        am = GetUnit(FACTION_BLUE + 1);
        rg = GetUnit(FACTION_RED + 1);
        am->pCharacterData = &gCharacterData[GRADO_CHAR_AMELIA];
        am->pClassData = &gClassData[CLASS_RECRUIT];
        am->index = FACTION_BLUE + 1;
        am->maxHP = 40; am->curHP = 40; am->pow = 5; am->skl = 5; am->spd = 5; am->def = 2; am->res = 0; am->lck = 0;
        am->xPos = 2; am->yPos = 8;
        am->items[0] = MakeNewItem(ITEM_LANCE_IRON);
        am->ranks[ITYPE_LANCE] = WPN_EXP_C;
        rg->pCharacterData = &gCharacterData[GRADO_CHAR_CH01_BRIGAND];
        rg->pClassData = &gClassData[CLASS_FIGHTER];
        rg->index = FACTION_RED + 1;
        rg->maxHP = 30; rg->curHP = 30; rg->pow = 10; rg->skl = 10; rg->spd = 5; rg->def = 5; rg->res = 0; rg->lck = 0;
        rg->xPos = 10; rg->yPos = 8;
        rg->items[0] = MakeNewItem(ITEM_AXE_IRON);
        rg->ranks[ITYPE_AXE] = WPN_EXP_C;
        rg->ai1 = AI_A_00;
        rg->ai2 = AI_B_03;
        gBmMapUnit[8][2] = (u8)am->index;
        gBmMapUnit[8][10] = (u8)rg->index;
        /* 1. Out of mov+range (dist 8 > mov 5 + 1): threat == 0 and range-guard holds (10,8). */
        EXPECT(LegalEstimateEnemyThreatAt(am, 2, 8, NULL) == 0);
        memset(&rgRep, 0, sizeof(rgRep));
        EXPECT(LegalActEnemyUnit(rg, &rgRep) == 1);
        EXPECT(rg->xPos == 10 && rg->yPos == 8 && rgRep.enemyPhaseCombats == 0);
        /* 2. Target enters mov+range (6,8 -> dist 4 <= mov 5 + 1, not adjacent): range-guard moves & attacks! */
        gBmMapUnit[8][2] = 0;
        am->xPos = 6; am->yPos = 8;
        gBmMapUnit[8][6] = (u8)am->index;
        rg->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        EXPECT(LegalEstimateEnemyThreatAt(am, 6, 8, NULL) > 0);
        memset(&rgRep, 0, sizeof(rgRep));
        EXPECT(LegalActEnemyUnit(rg, &rgRep) == 1);
        EXPECT(abs(rg->xPos - am->xPos) + abs(rg->yPos - am->yPos) == 1
               && !(rg->xPos == 10 && rg->yPos == 8)
               && rgRep.enemyPhaseCombats == 1);
        /* 3. Negative control { AI_A_03, AI_B_03 }: stationary guard never moves for dist-4 target! */
        gBmMapUnit[rg->yPos][rg->xPos] = 0;
        rg->xPos = 10; rg->yPos = 8;
        gBmMapUnit[8][10] = (u8)rg->index;
        rg->ai1 = AI_A_03;
        rg->ai2 = AI_B_03;
        rg->ai_config = 0;
        rg->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        am->curHP = 40;
        EXPECT(LegalEstimateEnemyThreatAt(am, 6, 8, NULL) == 0);
        memset(&rgRep, 0, sizeof(rgRep));
        EXPECT(LegalActEnemyUnit(rg, &rgRep) == 1);
        EXPECT(rg->xPos == 10 && rg->yPos == 8 && rgRep.enemyPhaseCombats == 0);
        /* 4. Negative control { AI_A_00, AI_B_03, ai_config=AI_UNIT_CONFIG_FLAG_STAY }: stay bit locks movement! */
        rg->ai1 = AI_A_00;
        rg->ai2 = AI_B_03;
        rg->ai_config = AI_UNIT_CONFIG_FLAG_STAY;
        rg->state &= ~(US_UNSELECTABLE | US_HAS_MOVED);
        EXPECT(LegalEstimateEnemyThreatAt(am, 6, 8, NULL) == 0);
        memset(&rgRep, 0, sizeof(rgRep));
        EXPECT(LegalActEnemyUnit(rg, &rgRep) == 1);
        EXPECT(rg->xPos == 10 && rg->yPos == 8 && rgRep.enemyPhaseCombats == 0);
        rg->ai_config = 0;
    }

    sUseControlledRn = 1;

    /* Qualify legal_turn_clearability_passed ONLY after all 20 chapters AND all 7 control
     * families (secondary weapon, exposed escort, terrain regeneration, Sleep staff AI,
     * Restore recovery, blocked route, and CH-07 ballistae) succeed! */
    sLegalTurnClearabilityPassed = (
        sLegalTurnChaptersCleared == 20
        && sLegalTurnTeleportViolations == 0
        && sLegalTurnDoubleActionViolations == 0
        && sLegalTurnRangeViolations == 0
        && sLegalTurnSecondaryWeaponControlVerified
        && sLegalTurnExposedEscortRejected
        && sLegalTurnRegenNegControlVerified
        && sLegalTurnSleepControlVerified
        && sLegalTurnRestoreControlVerified
        && sLegalTurnBlockedRouteRejected
        && sLegalTurnBallistaControlVerified
    ) ? 1 : 0;
    EXPECT(sLegalTurnClearabilityPassed == 1);

    /* Qualify no_grind_sim_passed ONLY when BOTH resource-budget AND legal-turn clearability
     * (plus all controls) succeed! */
    sNoGrindSimPassed = (sResourceBudgetSimPassed && sLegalTurnClearabilityPassed) ? 1 : 0;
    EXPECT(sNoGrindSimPassed == 1);
}

/* =========================================================================
 * 5. TEST-SHOP: Every authored shop (8 shops across 22 chapters: 4 Armories +
 *    4 Vendors) exercised via REAL providers/bmmenu.c Armory/Vendor usability,
 *    REAL decoded map terrain, and REAL src/bmitem.c GetItemType/Cost/MaxUses!
 * ========================================================================= */
int __wrap_GetAvailableTileEventCommand(s8 x, s8 y)
{
    const EventListScr * p = TestGetChapterLocationEvents(gPlaySt.chapterIndex);

    if (p == NULL || GetBattleMapKind() == BATTLEMAP_KIND_SKIRMISH)
        return TILE_COMMAND_NONE;

    while ((p[0] & 0xFFFFu) != EVT_LIST_CMD_END)
    {
        u16 cmd = (u16)(p[0] & 0xFFFFu);
        u16 flag = (u16)((p[0] >> 16) & 0xFFFFu);
        if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL
            || cmd == EVT_LIST_CMD_CHES || cmd == EVT_LIST_CMD_SHOP)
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

static int IsShopItemAllowedForType(u8 stype, u16 itemId)
{
    int wtype = GetItemType(itemId);
    if (stype == TILE_COMMAND_ARMORY)
        return (wtype == ITYPE_SWORD || wtype == ITYPE_LANCE
             || wtype == ITYPE_AXE || wtype == ITYPE_BOW);
    if (stype == TILE_COMMAND_VENDOR)
        return (wtype == ITYPE_STAFF || wtype == ITYPE_ANIMA
             || wtype == ITYPE_LIGHT || wtype == ITYPE_DARK || wtype == ITYPE_ITEM);
    if (stype == TILE_COMMAND_SECRET)
        return (wtype == ITYPE_SWORD || wtype == ITYPE_LANCE
             || wtype == ITYPE_AXE || wtype == ITYPE_BOW
             || wtype == ITYPE_STAFF || wtype == ITYPE_ANIMA
             || wtype == ITYPE_LIGHT || wtype == ITYPE_DARK || wtype == ITYPE_ITEM);
    return 0;
}

static int IsShopInventoryTypeConsistent(u8 stype, const u16 * list)
{
    int i;
    if (list == NULL || list[0] == 0)
        return 0;
    for (i = 0; list[i] != 0; i++)
    {
        if (!IsShopItemAllowedForType(stype, list[i]))
            return 0;
    }
    return 1;
}

static void ValidateShopInventory(u8 stype, const u16 * list, int expectedMinItems, int * outHasDoorKey, int * outHasChestKey, int * outHasMasterSeal)
{
    int count = 0;
    EXPECT(list != NULL);
    EXPECT(IsShopInventoryTypeConsistent(stype, list) == 1);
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

    /* Negative controls for shop-type <-> item-category invariant (#694 / TC-GRADO-SHOP-TYPE-001) */
    {
        static const u16 kBadArmoryWithItem[] = { ITEM_SWORD_IRON, ITEM_VULNERARY, 0 };
        static const u16 kBadArmoryWithKey[] = { ITEM_LANCE_STEEL, ITEM_CHESTKEY, 0 };
        static const u16 kBadArmoryWithSeal[] = { ITEM_LANCE_SILVER, ITEM_MASTERSEAL, 0 };
        static const u16 kBadArmoryWithTome[] = { ITEM_SWORD_STEEL, ITEM_ANIMA_FIRE, 0 };
        static const u16 kBadVendorWithWeapon[] = { ITEM_STAFF_HEAL, ITEM_SWORD_STEEL, 0 };
        static const u16 kBadVendorWithHandAxe[] = { ITEM_VULNERARY, ITEM_AXE_HANDAXE, 0 };
        EXPECT(IsShopInventoryTypeConsistent(TILE_COMMAND_ARMORY, kBadArmoryWithItem) == 0);
        EXPECT(IsShopInventoryTypeConsistent(TILE_COMMAND_ARMORY, kBadArmoryWithKey) == 0);
        EXPECT(IsShopInventoryTypeConsistent(TILE_COMMAND_ARMORY, kBadArmoryWithSeal) == 0);
        EXPECT(IsShopInventoryTypeConsistent(TILE_COMMAND_ARMORY, kBadArmoryWithTome) == 0);
        EXPECT(IsShopInventoryTypeConsistent(TILE_COMMAND_VENDOR, kBadVendorWithWeapon) == 0);
        EXPECT(IsShopInventoryTypeConsistent(TILE_COMMAND_VENDOR, kBadVendorWithHandAxe) == 0);
    }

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

    /* 1. CH-02 Capital Armory (1, 10): gated by GRADO_FLAG_CH02_SHOP_OPEN (T2 CENTRAL, T4 COUNCIL, T5 LOCAL) */
    ResetWorld(CHAPTER_L_2, 0, 1);
    GradoCh02_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 2; amelia->yPos = 10; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_NOTSHOWN); /* Negative control: non-armory tile */
    amelia->xPos = 1; amelia->yPos = 10;
    EXPECT(gGradoM9ChapterTerrains[CHAPTER_L_2].tiles[10][1] == TERRAIN_ARMORY);
    sTestBmMapTerrainRows[10][1] = TERRAIN_ARMORY;
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_DISABLED); /* Greyed-out with closed help before choice */
    GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_CENTRAL);
    GradoCh02_TryOpenShopForTurn(2);
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    list = FindShopListAt(&gGradoCh02Events, 1, 10, &stype);
    EXPECT(stype == TILE_COMMAND_ARMORY);
    ValidateShopInventory(stype, list, 10, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 2. CH-06 Envoy Vendor (2, 2) */
    ResetWorld(GRADO_CHAPTER_CH06, 0, 1);
    GradoCh06_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 2; amelia->yPos = 2; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    EXPECT(gGradoM9ChapterTerrains[GRADO_CHAPTER_CH06].tiles[2][2] == TERRAIN_VENDOR);
    sTestBmMapTerrainRows[2][2] = TERRAIN_VENDOR;
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    list = FindShopListAt(&gGradoCh06Events, 2, 2, &stype);
    EXPECT(stype == TILE_COMMAND_VENDOR);
    ValidateShopInventory(stype, list, 7, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 3. CH-08 Salt Road Armory (3, 11) + Gerik/Marisa/Tethys join verification */
    ResetWorld(GRADO_CHAPTER_CH08, 0, 1);
    GradoCh08_InitOpeningState();
    EXPECT(GetUnitFromCharId(GRADO_CHAR_GERIK) != NULL);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_MARISA) != NULL);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_TETHYS) != NULL);
    EXPECT(GetUnitItemSlot(GetUnitFromCharId(GRADO_CHAR_MARISA), ITEM_SWORD_KILLER) >= 0);
    EXPECT(GetUnitFromCharId(GRADO_CHAR_MARISA)->ranks[ITYPE_SWORD] >= WPN_EXP_C);
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 5; amelia->yPos = 13; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    EXPECT(gGradoM9ChapterTerrains[GRADO_CHAPTER_CH08].tiles[13][5] == TERRAIN_ARMORY);
    sTestBmMapTerrainRows[13][5] = TERRAIN_ARMORY;
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    list = FindShopListAt(&gGradoCh08Events, 5, 13, &stype);
    EXPECT(stype == TILE_COMMAND_ARMORY);
    ValidateShopInventory(stype, list, 9, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 4. CH-09 Relief Station Vendor (13, 3): locked before Visit -> unlocked after Visit */
    ResetWorld(GRADO_CHAPTER_CH09, 0, 1);
    GradoCh09_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 19; amelia->yPos = 3; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    EXPECT(gGradoM9ChapterTerrains[GRADO_CHAPTER_CH09].tiles[3][19] == TERRAIN_VENDOR);
    sTestBmMapTerrainRows[3][19] = TERRAIN_VENDOR;
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_DISABLED); /* Greyed-out with Visit-first help */
    GradoCh09_VisitReliefStation();
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    list = FindShopListAt(&gGradoCh09Events, 19, 3, &stype);
    EXPECT(stype == TILE_COMMAND_VENDOR);
    ValidateShopInventory(stype, list, 7, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 5. CH-14 Garrison Armory (5, 10) */
    ResetWorld(GRADO_CHAPTER_CH14, 0, 1);
    GradoCh14_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 5; amelia->yPos = 15; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    EXPECT(gGradoM9ChapterTerrains[GRADO_CHAPTER_CH14].tiles[15][5] == TERRAIN_ARMORY);
    sTestBmMapTerrainRows[15][5] = TERRAIN_ARMORY;
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    list = FindShopListAt(&gGradoCh14Events, 5, 15, &stype);
    EXPECT(stype == TILE_COMMAND_ARMORY);
    ValidateShopInventory(stype, list, 10, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 6. CH-15 Rausten Temple Vendor (4, 2): open on FULL/LIMITED, closed on REFUSE */
    ResetWorld(GRADO_CHAPTER_CH15, 0, 1);
    GradoCh15_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 4; amelia->yPos = 2; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    EXPECT(gGradoM9ChapterTerrains[GRADO_CHAPTER_CH15].tiles[2][4] == TERRAIN_VENDOR);
    sTestBmMapTerrainRows[2][4] = TERRAIN_VENDOR;
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_REFUSE);
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_DISABLED); /* Greyed-out with closed help */
    list = FindShopListAt(&gGradoCh15Events, 4, 2, &stype);
    EXPECT(stype == TILE_COMMAND_VENDOR);
    ValidateShopInventory(stype, list, 9, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 7. CH-16 Imperial Vault Armory (16, 3): pure endgame Silver + Killer weapon suite */
    ResetWorld(GRADO_CHAPTER_CH16, 0, 1);
    GradoCh16_InitOpeningState();
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 22; amelia->yPos = 3; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    EXPECT(gGradoM9ChapterTerrains[GRADO_CHAPTER_CH16].tiles[3][22] == TERRAIN_ARMORY);
    sTestBmMapTerrainRows[3][22] = TERRAIN_ARMORY;
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_ENABLED);
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    list = FindShopListAt(&gGradoCh16Events, 22, 3, &stype);
    EXPECT(stype == TILE_COMMAND_ARMORY);
    ValidateShopInventory(stype, list, 8, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* 8. CH-16 Imperial Vault Vendor (23, 3): pure endgame magic, staves, Elixir, Chest Key & Master Seal */
    amelia->xPos = 23; amelia->yPos = 3; amelia->state &= ~US_HAS_MOVED;
    gActiveUnit = amelia;
    EXPECT(gGradoM9ChapterTerrains[GRADO_CHAPTER_CH16].tiles[3][23] == TERRAIN_VENDOR);
    sTestBmMapTerrainRows[3][23] = TERRAIN_VENDOR;
    EXPECT(VendorCommandUsability(NULL, 0) == MENU_ENABLED);
    EXPECT(ArmoryCommandUsability(NULL, 0) == MENU_NOTSHOWN);
    list = FindShopListAt(&gGradoCh16Events, 23, 3, &stype);
    EXPECT(stype == TILE_COMMAND_VENDOR);
    ValidateShopInventory(stype, list, 8, &hasDoorKey, &hasChestKey, &hasMasterSeal);
    sShopsVerified++;

    /* Redundant key + promotion purchase supply across campaign Vendors */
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
     * Dynamically execute EVERY free promotion-item source across ALL 22
     * chapters through real inventory acquisition:
     *   (a) Enemy-held drops (US_DROP_ITEM + real GetUnitLastItem -> UnitAddItem)
     *   (b) Every TILE_COMMAND_CHEST via REAL StartAvailableChestTileEvent
     *       (preserving CH-04's separate native_flags.c route, with ZERO fallback!)
     *   (c) Ending-scene EventScr GIVEITEMTO (CH-08 Tax Post Master Seal)
     * Derive sFreePromoItemsCount strictly from observed acquired items, and verify
     * BOTH missing-registration negative controls on CH-12 (15,2):
     *   - Missing Grado_TryDispatchScriptedChest registration (LOCA still present)
     *   - Missing LOCA registration (filtered locationBasedEvents)
     * BOTH MUST fail promotion-supply qualification!
     * --------------------------------------------------------------------- */
    {
        int observedCounts[7];
        int missingDispatchCounts[7];
        int missingLocaCounts[7];
        EventListScr filteredCh12Loc[32];
        int ch04RouteObserved = 0;
        int runKind;

        memset(observedCounts, 0, sizeof(observedCounts));
        memset(missingDispatchCounts, 0, sizeof(missingDispatchCounts));
        memset(missingLocaCounts, 0, sizeof(missingLocaCounts));
        EXPECT(BuildFilteredLocationEventsWithoutChest(GRADO_CHAPTER_CH12, 21, 2, filteredCh12Loc, 32) == 1);

        for (runKind = 0; runKind < 3; runKind++)
        {
            int * targetCounts = (runKind == 0) ? observedCounts
                : (runKind == 1) ? missingDispatchCounts : missingLocaCounts;
            int chIdx;

            sVanillaChestOpeningCalls = 0;
            if (runKind == 1)
            {
                /* Missing Grado_TryDispatchScriptedChest registration while LOCA remains present */
                sSuppressChestDispatch = 1;
                sSuppressChestDispatchCh = GRADO_CHAPTER_CH12;
                sSuppressChestDispatchX = 21;
                sSuppressChestDispatchY = 2;
            }
            else if (runKind == 2)
            {
                /* Missing LOCA registration via filtered CH-12 locationBasedEvents */
                sOverrideLocEventsChapter = GRADO_CHAPTER_CH12;
                sOverrideLocEvents = filteredCh12Loc;
            }

            for (chIdx = 0; chIdx < 22; chIdx++)
            {
                u8 ch = kChapters[chIdx].ch;
                const struct ChapterEventGroup * grp = GetChapterEventDataPointer(ch);
                const EventListScr * locEv = TestGetChapterLocationEvents(ch);
                struct Unit * amelia;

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

                /* (b) Execute EVERY chest in locationBasedEvents strictly via REAL
                 * StartAvailableChestTileEvent(cx, cy) — ZERO unregistered fallback! */
                if (locEv != NULL)
                {
                    const EventListScr * ev = locEv;
                    while ((ev[0] & 0xFFFFu) != EVT_LIST_CMD_END)
                    {
                        u16 cmd = (u16)(ev[0] & 0xFFFFu);
                        if (cmd == EVT_LIST_CMD_LOCA || cmd == EVT_LIST_CMD_VILL || cmd == EVT_LIST_CMD_CHES)
                        {
                            u32 xy = (u32)ev[2];
                            s8 cx = (s8)(xy & 0xFFu);
                            s8 cy = (s8)((xy >> 8) & 0xFFu);
                            u8 tcmd = (u8)((xy >> 16) & 0xFFu);
                            if (tcmd == TILE_COMMAND_CHEST)
                            {
                                struct ExecTrace trChest;
                                int slot;
                                int realDispBefore = sRealScriptedChestDispatches;
                                memset(&trChest, 0, sizeof(trChest));
                                UnitClearInventory(amelia);
                                amelia->xPos = cx;
                                amelia->yPos = cy;
                                gActiveUnit = amelia;
                                sDispatchCallEvent = 1;
                                sActiveExecTrace = &trChest;
                                StartAvailableChestTileEvent(cx, cy);
                                sDispatchCallEvent = 0;
                                sActiveExecTrace = NULL;

                                if (runKind == 0 && ch == CHAPTER_L_4 && cx == 14 && cy == 3)
                                {
                                    EXPECT(sRealScriptedChestDispatches == realDispBefore);
                                    EXPECT(GetItemIndex(amelia->items[0]) == ITEM_LOCKPICK);
                                    ch04RouteObserved = 1;
                                }

                                for (slot = 0; slot < UNIT_ITEM_COUNT; slot++)
                                {
                                    u16 gotId = GetItemIndex(amelia->items[slot]);
                                    for (p = 0; p < 7; p++)
                                        if (gotId == kAllPromoItems[p])
                                            targetCounts[p]++;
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

            if (runKind == 1)
            {
                EXPECT(sVanillaChestOpeningCalls == 1);
                sSuppressChestDispatch = 0;
            }
            else if (runKind == 2)
            {
                sOverrideLocEvents = NULL;
                sOverrideLocEventsChapter = 0xFF;
            }
        }

        EXPECT(ch04RouteObserved == 1);

        /* Compute dynamically observed total & qualify supply (all 7 types >=1, Master Seals >=3, total >=9) */
        {
            static const int kMinRequired[7] = { 1, 1, 1, 1, 1, 1, 3 };
            int obsTotal = 0, missDispTotal = 0, missLocaTotal = 0;
            int obsQualified = 1, missDispQualified = 1, missLocaQualified = 1;
            for (p = 0; p < 7; p++)
            {
                sObservedFreePromoByType[p] = observedCounts[p];
                obsTotal      += observedCounts[p];
                missDispTotal += missingDispatchCounts[p];
                missLocaTotal += missingLocaCounts[p];
                if (observedCounts[p]        < kMinRequired[p]) obsQualified = 0;
                if (missingDispatchCounts[p] < kMinRequired[p]) missDispQualified = 0;
                if (missingLocaCounts[p]     < kMinRequired[p]) missLocaQualified = 0;
            }
            if (obsTotal < 9)      obsQualified = 0;
            if (missDispTotal < 9) missDispQualified = 0;
            if (missLocaTotal < 9) missLocaQualified = 0;

            sFreePromoItemsCount = obsTotal;
            EXPECT(obsQualified == 1);
            EXPECT(sFreePromoItemsCount == 9);
            EXPECT(sObservedFreePromoByType[6] == 3); /* 3 free Master Seals: CH-08, CH-12, CH-17 */

            /* BOTH missing-registration negative controls MUST drop Master Seal 3->2 and fail qualification! */
            EXPECT(missDispTotal == obsTotal - 1);
            EXPECT(missingDispatchCounts[6] == observedCounts[6] - 1);
            EXPECT(missDispQualified == 0);
            EXPECT(missLocaTotal == obsTotal - 1);
            EXPECT(missingLocaCounts[6] == observedCounts[6] - 1);
            EXPECT(missLocaQualified == 0);
            sMissingPromoRewardNegFailed = 1;
            sChestMissingRegistrationNegControlsVerified = 1;
        }
    }
}

/* =========================================================================
 * 8. Seeded Early Balance, Jagen Chip & CH-02 Boss Drus Combat Regressions
 *    (Issue #568 / TC-GRADO-BALANCE-001 — Findings 3 & 4)
 *
 * Exercises REAL seeded Grado_LoadUnitWithDifficulty (src/bmunit.c::UnitAutolevel
 * -> src/bmbattle.c::GetAutoleveledStatIncrease -> GetStatIncrease randomized
 * rounding via real src/rng.c InitRN) and REAL src/bmbattle.c battle evaluation
 * (ComputeProductionBattleStats & BattleGenerateReal) plus REAL CH-02 Throne
 * terrain bonuses and start-of-phase +3 HP throne healing!
 * ========================================================================= */
#define BALANCE_SEED_COUNT 64
#define BALANCE_CHIP_ROW_COUNT 7

struct BalanceChipStats
{
    const char * key;
    int minHp;
    int maxHp;
    int minRemHp;
    int maxRemHp;
    int maxAtkHits;
    int maxCounterDmg;
};

static struct BalanceChipStats sBalanceChipRows[BALANCE_CHIP_ROW_COUNT] = {
    { "ch00_easy_lv1_fighter", 999, 0, 999, -1, 0, 0 },
    { "ch00_easy_lv2_fighter", 999, 0, 999, -1, 0, 0 },
    { "ch00_normal_lv3_fighter", 999, 0, 999, -1, 0, 0 },
    { "ch00_normal_lv4_fighter", 999, 0, 999, -1, 0, 0 },
    { "ch00_hard_lv3_fighter", 999, 0, 999, -1, 0, 0 },
    { "ch01_normal_lv5_brigand", 999, 0, 999, -1, 0, 0 },
    { "ch01_normal_lv5_mercenary", 999, 0, 999, -1, 0, 0 }
};

static int sBalanceSeedsTested = 0;
static int sBalanceAmeliaEasyMinHit = 999;
static int sBalanceAmeliaEasyMinDoubleDmg = 999;
static int sBalanceAmeliaEasyMaxCounterDmg = 0;
static int sBalanceAmeliaEasyZeroAsPenalty = 1;
static int sBalanceAmeliaEasyAlwaysDoubles = 1;
static int sBalanceAmeliaEasyNeverDoubled = 1;
static int sBalanceDrusThroneDefBonus = 0;
static int sBalanceDrusThroneHealPerTurn = 0;
static int sBalanceDrusAmeliaUnassistedAs = 0;
static int sBalanceDrusAs = 0;
static int sBalanceDrusAmeliaSingleDmg = 0;
static int sBalanceDrusAmeliaUnassistedKilled = 0;
static int sBalanceDrusThroneHealSurvivesSecondHit = 0;
static int sBalanceDrusOdoAmeliaSamePhaseKilled = 0;
static int sBalanceDrusOdoRelayAdjacentVerified = 0;
static int sBalanceDrusOdoEndHp = 0;
static int sBalanceDrusAmeliaEndHpOdoCombo = 0;
static int sBalanceDrusDuesselChipTurns = 0;
static int sBalanceDrusDuesselEnemyPhaseAttacks = 0;
static int sBalanceDrusDuesselThroneHealedTotal = 0;
static int sBalanceDrusDuesselEndHp = 0;
static int sBalanceDrusDuesselAmeliaKilled = 0;
static int sBalanceDrusAmeliaEndHpDuesselCombo = 0;
static int sOrig8VeraFireSingleDmg = 0;
static int sOrig8VeraFireDoubles = 0;
static int sOrig8VeraThunderSingleDmg = 0;
static int sOrig8VeraThunderZeroAsPenalty = 0;
static int sOrig8VeraPrefixedNegSingleDmg = 0;
static int sOrig8VeraPrefixedNegDoubles = 0;
static int sOrig8HalricCh08SingleDmg = 0;
static int sOrig8HalricCh08HitPct = 0;
static int sOrig8HalricCh08NeverDoubled = 0;
static int sOrig8HalricCh08SurvivesTwoCounters = 0;
static int sOrig8HalricCh08SteelSingleDmg = 0;
static int sOrig8HalricCh08SteelHitPct = 0;
static int sOrig8HalricCh08SteelNeverDoubled = 0;
static int sOrig8HalricCh08SteelSurvivesTwoCounters = 0;

static int LegalAdjacentTradeSlot0(struct Unit * a, struct Unit * b)
{
    int dx;
    int dy;
    u16 tmp;

    if (a == NULL || b == NULL)
        return 0;
    if (UNIT_FACTION(a) != UNIT_FACTION(b))
        return 0;
    dx = a->xPos - b->xPos;
    if (dx < 0)
        dx = -dx;
    dy = a->yPos - b->yPos;
    if (dy < 0)
        dy = -dy;
    /* MakeTradeTargetList (src/bmtarget.c:343) permits only orthogonally adjacent allies. */
    if (dx + dy != 1)
        return 0;
    tmp = a->items[0];
    a->items[0] = b->items[0];
    b->items[0] = tmp;
    return 1;
}

static struct Unit * FindRedUnitAt(int x, int y, u8 classId, int level)
{
    int i;
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u) || (u->state & US_DEAD) != 0)
            continue;
        if (u->xPos == x && u->yPos == y
            && u->pClassData->number == classId
            && u->level == level)
            return u;
    }
    return NULL;
}

static void RecordDuesselSteelSwordChip(int rowIdx, struct Unit * duessel, struct Unit * foe)
{
    struct BattleUnit aBu, tBu;
    int dmg, counterDmg, atkHits, remHp;

    EXPECT(duessel != NULL && foe != NULL);
    EXPECT(GetItemIndex(duessel->items[0]) == ITEM_SWORD_STEEL);
    PlaceAttackerAtRange(duessel, foe, 1);
    ComputeProductionBattleStats(duessel, 0, foe, 1, &aBu, &tBu);

    dmg = (aBu.battleAttack > tBu.battleDefense) ? (aBu.battleAttack - tBu.battleDefense) : 0;
    counterDmg = (tBu.battleAttack > aBu.battleDefense) ? (tBu.battleAttack - aBu.battleDefense) : 0;
    atkHits = (aBu.battleSpeed - tBu.battleSpeed >= 4) ? 2 : 1;
    remHp = foe->maxHP - dmg * atkHits;
    if (remHp < 0)
        remHp = 0;

    if (foe->maxHP < sBalanceChipRows[rowIdx].minHp)
        sBalanceChipRows[rowIdx].minHp = foe->maxHP;
    if (foe->maxHP > sBalanceChipRows[rowIdx].maxHp)
        sBalanceChipRows[rowIdx].maxHp = foe->maxHP;
    if (remHp < sBalanceChipRows[rowIdx].minRemHp)
        sBalanceChipRows[rowIdx].minRemHp = remHp;
    if (remHp > sBalanceChipRows[rowIdx].maxRemHp)
        sBalanceChipRows[rowIdx].maxRemHp = remHp;
    if (atkHits > sBalanceChipRows[rowIdx].maxAtkHits)
        sBalanceChipRows[rowIdx].maxAtkHits = atkHits;
    if (counterDmg > sBalanceChipRows[rowIdx].maxCounterDmg)
        sBalanceChipRows[rowIdx].maxCounterDmg = counterDmg;
}

static void ExecuteDeterministicRealBattle(struct Unit * actor, struct Unit * target, int seed)
{
    InitRN(seed);
    gActionData.scriptedBattleHits = 0;
    BattleGenerateReal(actor, target);
    if (gBattleActor.canCounter)
        gBattleActor.unit.items[gBattleActor.weaponSlotIndex] = gBattleActor.weapon;
    if (gBattleTarget.canCounter)
        gBattleTarget.unit.items[gBattleTarget.weaponSlotIndex] = gBattleTarget.weapon;
    UpdateUnitFromBattle(actor, &gBattleActor);
    UpdateUnitFromBattle(target, &gBattleTarget);
}

static void RunTestBalanceEarlyViabilityJagenAndDrus(void)
{
    int savedControlled = sUseControlledRn;
    int s;
    int allHitNoCritSeed = 0;

    sUseControlledRn = 0;

    /* 1. Seeded Grado_LoadUnitWithDifficulty + real ComputeProductionBattleStats across 64 seeds */
    for (s = 0; s < BALANCE_SEED_COUNT; s++)
    {
        int seed = 0x1001 + s * 131;
        struct Unit * amelia;
        struct Unit * duessel;
        struct Unit * foe1;
        struct Unit * foe2;

        /* CH-00 Easy: Amelia Slim Lance viability + Duessel Steel Sword chip on Lv1 & Lv2 Fighters */
        ResetWorld(CHAPTER_L_PROLOGUE, 0, 0);
        InitRN(seed);
        GradoCh00_InitOpeningState();
        amelia  = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        foe1    = FindRedUnitAt(12, 4, CLASS_FIGHTER, 1);
        foe2    = FindRedUnitAt(12, 6, CLASS_FIGHTER, 2);
        EXPECT(amelia != NULL && duessel != NULL && foe1 != NULL && foe2 != NULL);
        EXPECT(GetItemIndex(amelia->items[0]) == ITEM_LANCE_SLIM);
        {
            struct Unit * easyFoes[2];
            int k;
            easyFoes[0] = foe1;
            easyFoes[1] = foe2;
            for (k = 0; k < 2; k++)
            {
                struct BattleUnit aBu, tBu;
                int dmg, counterDmg, atkHits, dfdHits;
                PlaceAttackerAtRange(amelia, easyFoes[k], 1);
                ComputeProductionBattleStats(amelia, 0, easyFoes[k], 1, &aBu, &tBu);
                dmg = (aBu.battleAttack > tBu.battleDefense) ? (aBu.battleAttack - tBu.battleDefense) : 0;
                counterDmg = (tBu.battleAttack > aBu.battleDefense) ? (tBu.battleAttack - aBu.battleDefense) : 0;
                atkHits = (aBu.battleSpeed - tBu.battleSpeed >= 4) ? 2 : 1;
                dfdHits = (tBu.battleSpeed - aBu.battleSpeed >= 4) ? 2 : 1;
                if (aBu.battleSpeed != amelia->spd)
                    sBalanceAmeliaEasyZeroAsPenalty = 0;
                if (atkHits != 2)
                    sBalanceAmeliaEasyAlwaysDoubles = 0;
                if (dfdHits != 1)
                    sBalanceAmeliaEasyNeverDoubled = 0;
                if (aBu.battleEffectiveHitRate < sBalanceAmeliaEasyMinHit)
                    sBalanceAmeliaEasyMinHit = aBu.battleEffectiveHitRate;
                if (dmg * atkHits < sBalanceAmeliaEasyMinDoubleDmg)
                    sBalanceAmeliaEasyMinDoubleDmg = dmg * atkHits;
                if (counterDmg > sBalanceAmeliaEasyMaxCounterDmg)
                    sBalanceAmeliaEasyMaxCounterDmg = counterDmg;
            }
        }
        RecordDuesselSteelSwordChip(0, duessel, foe1);
        RecordDuesselSteelSwordChip(1, duessel, foe2);

        /* CH-00 Normal: Duessel Steel Sword chip on autoleveled Lv3 & Lv4 Fighters */
        ResetWorld(CHAPTER_L_PROLOGUE, 0, 1);
        InitRN(seed);
        GradoCh00_InitOpeningState();
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        foe1    = FindRedUnitAt(12, 4, CLASS_FIGHTER, 3);
        foe2    = FindRedUnitAt(12, 6, CLASS_FIGHTER, 4);
        EXPECT(duessel != NULL && foe1 != NULL && foe2 != NULL);
        RecordDuesselSteelSwordChip(2, duessel, foe1);
        RecordDuesselSteelSwordChip(3, duessel, foe2);

        /* CH-00 Hard: Duessel Steel Sword chip on autoleveled +2 Hard Lv3 Fighter */
        ResetWorld(CHAPTER_L_PROLOGUE, PLAY_FLAG_HARD, 1);
        InitRN(seed);
        GradoCh00_InitOpeningState();
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        foe1    = FindRedUnitAt(12, 4, CLASS_FIGHTER, 3);
        EXPECT(duessel != NULL && foe1 != NULL);
        RecordDuesselSteelSwordChip(4, duessel, foe1);

        /* CH-01 Normal: Duessel Steel Sword chip on autoleveled Lv5 Brigand & Lv5 Mercenary */
        ResetWorld(CHAPTER_L_1, 0, 1);
        InitRN(seed);
        GradoCh01_InitOpeningState();
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        foe1    = FindRedUnitAt(11, 2, CLASS_BRIGAND, 5);
        foe2    = FindRedUnitAt(14, 3, CLASS_MERCENARY, 5);
        EXPECT(duessel != NULL && foe1 != NULL && foe2 != NULL);
        RecordDuesselSteelSwordChip(5, duessel, foe1);
        RecordDuesselSteelSwordChip(6, duessel, foe2);
    }
    sBalanceSeedsTested = BALANCE_SEED_COUNT;

    /* Real FE8 GetAutoleveledStatIncrease randomized rounding must produce both 21 and 22 HP
     * on CH-00 Normal Lv3 Fighter across seeded runs (unlike a floor-only model). */
    EXPECT(sBalanceChipRows[2].minHp == 21);
    EXPECT(sBalanceChipRows[2].maxHp == 22);
    EXPECT(sBalanceAmeliaEasyZeroAsPenalty == 1);
    EXPECT(sBalanceAmeliaEasyAlwaysDoubles == 1);
    EXPECT(sBalanceAmeliaEasyNeverDoubled == 1);
    EXPECT(sBalanceAmeliaEasyMinHit >= 75);
    EXPECT(sBalanceAmeliaEasyMinDoubleDmg >= 14);
    EXPECT(sBalanceAmeliaEasyMaxCounterDmg * 2 < 20);

    for (s = 0; s < BALANCE_CHIP_ROW_COUNT; s++)
    {
        EXPECT(sBalanceChipRows[s].maxAtkHits == 1);
        EXPECT(sBalanceChipRows[s].minRemHp > 0);
        EXPECT(sBalanceChipRows[s].maxCounterDmg == 0);
    }

    /* 2. Find a real InitRN seed where up to 3 consecutive combat strikes land (2RN < 38)
     *    without critting (1RN > 20), covering Odo (39% hit), Amelia (45% hit), Duessel (65% hit),
     *    and Drus (77% hit) against Throne Drus. */
    for (s = 1; s < 65535; s++)
    {
        int r0, r1, c0, r2, r3, c1, r4, r5, c2;
        InitRN(s);
        r0 = __real_NextRN_100(); r1 = __real_NextRN_100(); c0 = __real_NextRN_100();
        r2 = __real_NextRN_100(); r3 = __real_NextRN_100(); c1 = __real_NextRN_100();
        r4 = __real_NextRN_100(); r5 = __real_NextRN_100(); c2 = __real_NextRN_100();
        if (((r0 + r1) / 2) < 38 && c0 > 20
            && ((r2 + r3) / 2) < 38 && c1 > 20
            && ((r4 + r5) / 2) < 38 && c2 > 20)
        {
            allHitNoCritSeed = s;
            break;
        }
    }
    EXPECT(allHitNoCritSeed > 0);

    /* 3a. CH-02 Normal Boss Drus (Throne 14,1): verify unassisted Lv1 Amelia Heavy Spear
     * deals 17 dmg (AS 1 vs Drus AS 5), gets doubled and killed by Drus's 2 counters, and
     * Drus's +3 HP throne heal keeps him alive after a second 17-dmg attack across phases. */
    {
        struct Unit * amelia;
        struct Unit * drus;
        struct BattleUnit aBu, tBu;
        int healed;

        ResetWorld(CHAPTER_L_2, 0, 1);
        GradoCh02_InitOpeningState();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        drus   = GetUnitFromCharId(GRADO_CHAR_BOSS_CH02_DRUS);
        EXPECT(amelia != NULL && drus != NULL);
        EXPECT(gBmMapTerrain[drus->yPos][drus->xPos] == TERRAIN_THRONE);
        EXPECT(drus->maxHP == 34 && drus->curHP == 34);

        amelia->items[0] = (u16)MakeNewItem(ITEM_LANCE_HEAVYSPEAR);
        EXPECT(CanUnitUseWeapon(amelia, amelia->items[0]) == TRUE);
        amelia->xPos = 14;
        amelia->yPos = 2;

        ComputeProductionBattleStats(amelia, 0, drus, 1, &aBu, &tBu);
        sBalanceDrusThroneDefBonus = tBu.terrainDefense;
        sBalanceDrusAmeliaUnassistedAs = aBu.battleSpeed;
        sBalanceDrusAs = tBu.battleSpeed;
        sBalanceDrusAmeliaSingleDmg = aBu.battleAttack - tBu.battleDefense;
        EXPECT(sBalanceDrusThroneDefBonus == 3);
        EXPECT(sBalanceDrusAmeliaUnassistedAs == 1);
        EXPECT(sBalanceDrusAs == 5);
        EXPECT(sBalanceDrusAs - sBalanceDrusAmeliaUnassistedAs >= 4);
        EXPECT(sBalanceDrusAmeliaSingleDmg == 17);
        EXPECT(tBu.battleAttack - aBu.battleDefense == 17);

        ExecuteDeterministicRealBattle(amelia, drus, allHitNoCritSeed);
        EXPECT(drus->curHP == 17);
        EXPECT(amelia->curHP == 0);
        sBalanceDrusAmeliaUnassistedKilled = 1;

        /* Verify Enemy Phase start-of-turn Throne +3 HP recovery leaves Drus at 20 HP > 17 dmg */
        healed = LegalApplyStartOfPhaseTerrainRecovery(FACTION_RED, NULL);
        sBalanceDrusThroneHealPerTurn = healed;
        EXPECT(healed == 3);
        EXPECT(drus->curHP == 20);
        EXPECT(drus->curHP - sBalanceDrusAmeliaSingleDmg == 3);
        sBalanceDrusThroneHealSurvivesSecondHit = 1;
    }

    /* 3b. Assisted Team Takedown #1 (Same-Phase Odo Heavy Spear from sole range-1 tile (14,2) ->
     * Perrin at (13,2) legal adjacent Trade + legal mounted Rescue (Aid 15 >= Odo Con 15) to
     * vacate (14,2) -> Lv1 Amelia moves onto (14,2), adjacent Trades Heavy Spear from Perrin,
     * and finishes Drus at 0 counter damage on the exact same Player Phase!): */
    {
        struct Unit * amelia;
        struct Unit * odo;
        struct Unit * perrin;
        struct Unit * drus;
        const s8 * moveCostPerrin;
        const s8 * moveCostAmelia;

        ResetWorld(CHAPTER_L_2, 0, 1);
        GradoCh02_InitOpeningState();
        GradoCh02_RecruitOdo();
        GradoCh02_RecruitPerrin();
        amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        odo    = GetUnitFromCharId(GRADO_CHAR_ODO);
        perrin = GetUnitFromCharId(GRADO_CHAR_PERRIN);
        drus   = GetUnitFromCharId(GRADO_CHAR_BOSS_CH02_DRUS);
        EXPECT(amelia != NULL && odo != NULL && perrin != NULL && drus != NULL);
        EXPECT(UNIT_FACTION(odo) == FACTION_BLUE && UNIT_FACTION(perrin) == FACTION_BLUE);
        EXPECT(GetItemIndex(odo->items[1]) == ITEM_LANCE_HEAVYSPEAR);
        EquipUnitItemSlot(odo, 1);
        EXPECT(GetItemIndex(odo->items[0]) == ITEM_LANCE_HEAVYSPEAR);

        /* Verify exact CH-02 throne-room geometry: (14,2) and (13,2) are walkable floor,
         * while (13,1) and (15,1) are impassable walls so (14,2) is the sole range-1 attack tile. */
        moveCostPerrin = GetUnitMovementCost(perrin);
        moveCostAmelia = GetUnitMovementCost(amelia);
        EXPECT(moveCostPerrin[gBmMapTerrain[2][14]] > 0);
        EXPECT(moveCostPerrin[gBmMapTerrain[2][13]] > 0);
        EXPECT(moveCostAmelia[gBmMapTerrain[2][14]] > 0);
        EXPECT(moveCostAmelia[gBmMapTerrain[1][13]] < 0);
        EXPECT(moveCostAmelia[gBmMapTerrain[1][15]] < 0);

        /* Step 1: Odo attacks Drus (14,1) from (14,2) with Heavy Spear -> Drus 34 -> 15 HP. */
        odo->xPos = 14;
        odo->yPos = 2;
        ExecuteDeterministicRealBattle(odo, drus, allHitNoCritSeed);
        EXPECT(gBattleTarget.battleSpeed - gBattleActor.battleSpeed < 4);
        EXPECT(drus->curHP == 15);
        EXPECT(odo->curHP == 16);
        sBalanceDrusOdoEndHp = odo->curHP;

        /* Step 2: Perrin moves to adjacent walkable (13,2), legally Trades Heavy Spear from Odo
         * (dist 1), and legally Rescues Odo (Cavalier Aid 15 >= Knight Con 15) to vacate (14,2). */
        perrin->xPos = 13;
        perrin->yPos = 2;
        EXPECT(LegalAdjacentTradeSlot0(perrin, odo) == 1);
        EXPECT(GetItemIndex(perrin->items[0]) == ITEM_LANCE_HEAVYSPEAR);
        EXPECT(GetUnitAid(perrin) == 15);
        EXPECT(UNIT_CON(odo) == 15);
        EXPECT(GetUnitAid(perrin) >= UNIT_CON(odo));
        perrin->state |= US_RESCUING;
        perrin->rescue = odo->index;
        odo->state |= US_RESCUED;
        odo->rescue = perrin->index;
        odo->xPos = perrin->xPos;
        odo->yPos = perrin->yPos;

        /* Step 3: Amelia steps onto vacated (14,2) (adjacent to both Perrin (13,2) and Drus (14,1)),
         * legally Trades Heavy Spear from Perrin (dist 1), and kills 16-HP Drus before counter. */
        amelia->xPos = 14;
        amelia->yPos = 2;
        EXPECT(LegalAdjacentTradeSlot0(amelia, perrin) == 1);
        EXPECT(GetItemIndex(amelia->items[0]) == ITEM_LANCE_HEAVYSPEAR);
        sBalanceDrusOdoRelayAdjacentVerified = 1;

        ExecuteDeterministicRealBattle(amelia, drus, allHitNoCritSeed);
        EXPECT(drus->curHP == 0);
        EXPECT(amelia->curHP == 20);
        sBalanceDrusOdoAmeliaSamePhaseKilled = 1;
        sBalanceDrusAmeliaEndHpOdoCombo = amelia->curHP;
    }

    /* 3c. Assisted Team Takedown #2 (Multi-Turn Duessel Steel Axe Chip on (14,2) WITH Explicit
     * +3 HP/Turn Enemy-Phase Throne Healing AND Drus's AI_A_03 Stationary Enemy-Phase Attacks ->
     * Turn-3 Duessel Step-Aside (14,2)->(13,2) -> Lv1 Amelia (14,2) Heavy Spear Finisher): */
    {
        struct Unit * amelia;
        struct Unit * duessel;
        struct Unit * drus;
        int turns = 0;
        int epAttacks = 0;
        int throneHealedTotal = 0;

        ResetWorld(CHAPTER_L_2, 0, 1);
        GradoCh02_InitOpeningState();
        amelia  = GetUnitFromCharId(GRADO_CHAR_AMELIA);
        duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        drus    = GetUnitFromCharId(GRADO_CHAR_BOSS_CH02_DRUS);
        EXPECT(amelia != NULL && duessel != NULL && drus != NULL);
        EXPECT(GetItemIndex(duessel->items[1]) == ITEM_AXE_STEEL);
        EquipUnitItemSlot(duessel, 1);
        EXPECT(GetItemIndex(duessel->items[0]) == ITEM_AXE_STEEL);

        duessel->xPos = 14;
        duessel->yPos = 2;
        /* Execute 2 full Player Phase + Enemy Phase cycles while Duessel holds sole tile (14,2):
         * Steel Axe deals 7 dmg/hit vs Throne Drus (Drus deals 4 dmg/hit vs Duessel):
         * Turn 1 PP: 34->27 (Duessel 40->36); Turn 1 EP: +3->30, Drus AI_A_03 -> 30->23 (Duessel 36->32).
         * Turn 2 PP: 23->16 (Duessel 32->28); Turn 2 EP: +3->19, Drus AI_A_03 -> 19->12 (Duessel 28->24). */
        while (turns < 2)
        {
            turns++;
            ExecuteDeterministicRealBattle(duessel, drus, allHitNoCritSeed);
            EXPECT(duessel->curHP > 0);
            throneHealedTotal += LegalApplyStartOfPhaseTerrainRecovery(FACTION_RED, NULL);
            EXPECT(drus->ai1 == 3);
            ExecuteDeterministicRealBattle(drus, duessel, allHitNoCritSeed);
            epAttacks++;
            EXPECT(duessel->curHP > 0);
        }
        EXPECT(turns == 2);
        EXPECT(epAttacks == 2);
        EXPECT(throneHealedTotal == 6);
        EXPECT(drus->curHP == 12);
        EXPECT(duessel->curHP == 24);
        sBalanceDrusDuesselChipTurns = turns;
        sBalanceDrusDuesselEnemyPhaseAttacks = epAttacks;
        sBalanceDrusDuesselThroneHealedTotal = throneHealedTotal;
        sBalanceDrusDuesselEndHp = duessel->curHP;

        /* Turn 3 Player Phase: Duessel legally steps aside (14,2) -> walkable (13,2),
         * freeing sole attack tile (14,2) for Lv1 Amelia to deal 17 >= 12 lethal KO before counter. */
        duessel->xPos = 13;
        duessel->yPos = 2;
        amelia->items[0] = (u16)MakeNewItem(ITEM_LANCE_HEAVYSPEAR);
        amelia->xPos = 14;
        amelia->yPos = 2;
        ExecuteDeterministicRealBattle(amelia, drus, allHitNoCritSeed);
        EXPECT(drus->curHP == 0);
        EXPECT(amelia->curHP == 20);
        sBalanceDrusDuesselAmeliaKilled = 1;
        sBalanceDrusAmeliaEndHpDuesselCombo = amelia->curHP;
    }

    /* 3d. Issue #706 original-8 combat viability: Vera CH-05 Fire/Thunder (+ pre-redesign negative
     * control) and Halric CH-08 Steel Axe through real compiled src/bmbattle.c. */
    {
        struct Unit * vera;
        struct Unit * foe;
        struct BattleUnit aBu, tBu;
        struct Unit preVera;

        ResetWorld(GRADO_CHAPTER_CH05, 0, 1);
        GradoCh05_InitOpeningState();
        GradoCh05_RecruitVera();
        vera = GetUnitFromCharId(GRADO_CHAR_VERA);
        foe  = NULL;
        {
            int ri;
            for (ri = FACTION_RED + 1; ri < FACTION_PURPLE; ri++)
            {
                struct Unit * cand = GetUnit(ri);
                if (UNIT_IS_VALID(cand) && cand->pClassData->number == CLASS_ARCHER)
                {
                    foe = cand;
                    break;
                }
            }
        }
        EXPECT(vera != NULL && foe != NULL);
        EXPECT(GetItemIndex(vera->items[0]) == ITEM_ANIMA_FIRE);
        EXPECT(GetItemIndex(vera->items[1]) == ITEM_ANIMA_THUNDER);
        EXPECT(CanUnitUseWeapon(vera, vera->items[1]) != 0);

        ComputeProductionBattleStats(vera, 0, foe, 2, &aBu, &tBu);
        sOrig8VeraFireSingleDmg = aBu.battleAttack - tBu.battleDefense;
        sOrig8VeraFireDoubles   = (aBu.battleSpeed - tBu.battleSpeed >= 4) ? 1 : 0;
        EXPECT(sOrig8VeraFireSingleDmg >= 11);
        EXPECT(sOrig8VeraFireDoubles == 1);

        ComputeProductionBattleStats(vera, 1, foe, 2, &aBu, &tBu);
        sOrig8VeraThunderSingleDmg     = aBu.battleAttack - tBu.battleDefense;
        sOrig8VeraThunderZeroAsPenalty = (aBu.battleSpeed == vera->spd) ? 1 : 0;
        EXPECT(sOrig8VeraThunderSingleDmg >= 14);
        EXPECT(sOrig8VeraThunderZeroAsPenalty == 1);

        /* Negative control: pre-#706 Vera (3 Mag, 4 Skl, 5 Spd, Fire) fails to double & chips weakly. */
        preVera = *vera;
        preVera.pow = 3;
        preVera.skl = 4;
        preVera.spd = 5;
        ComputeProductionBattleStats(&preVera, 0, foe, 2, &aBu, &tBu);
        sOrig8VeraPrefixedNegSingleDmg = aBu.battleAttack - tBu.battleDefense;
        sOrig8VeraPrefixedNegDoubles   = (aBu.battleSpeed - tBu.battleSpeed >= 4) ? 1 : 0;
        EXPECT(sOrig8VeraPrefixedNegSingleDmg <= 8);
        EXPECT(sOrig8VeraPrefixedNegDoubles == 0);
    }

    {
        struct Unit * halric;
        struct Unit * foe;
        struct Unit * fortFoe;
        struct BattleUnit aBu, tBu;
        int counterDmg;

        ResetWorld(GRADO_CHAPTER_CH08, 0, 1);
        GradoCh08_InitOpeningState();
        GradoCh08_RecruitHalric();
        halric  = GetUnitFromCharId(GRADO_CHAR_HALRIC);
        fortFoe = GetUnitFromCharIdAndFaction(GRADO_CHAR_CH08_SALT_REBEL, FACTION_RED);
        foe     = NULL;
        {
            int ri;
            for (ri = FACTION_RED + 1; ri < FACTION_PURPLE; ri++)
            {
                struct Unit * cand = GetUnit(ri);
                if (UNIT_IS_VALID(cand) && cand->pClassData->number == CLASS_ARCHER)
                {
                    foe = cand;
                    break;
                }
            }
        }
        EXPECT(halric != NULL && foe != NULL && fortFoe != NULL);
        EXPECT(halric->level == 8);
        EXPECT(GetItemIndex(halric->items[0]) == ITEM_AXE_IRON);
        EXPECT(GetItemIndex(halric->items[1]) == ITEM_AXE_STEEL);
        EXPECT(CanUnitUseWeapon(halric, halric->items[1]) != 0);

        ComputeProductionBattleStats(halric, 0, foe, 1, &aBu, &tBu);
        sOrig8HalricCh08SingleDmg = aBu.battleAttack - tBu.battleDefense;
        sOrig8HalricCh08HitPct    = aBu.battleEffectiveHitRate;
        ComputeProductionBattleStats(halric, 0, fortFoe, 1, &aBu, &tBu);
        sOrig8HalricCh08NeverDoubled = (tBu.battleSpeed - aBu.battleSpeed < 4) ? 1 : 0;
        counterDmg = (tBu.battleAttack > aBu.battleDefense) ? (tBu.battleAttack - aBu.battleDefense) : 0;
        sOrig8HalricCh08SurvivesTwoCounters = (counterDmg * 2 < halric->maxHP) ? 1 : 0;
        EXPECT(sOrig8HalricCh08SingleDmg >= 16);
        EXPECT(sOrig8HalricCh08HitPct >= 75);
        EXPECT(sOrig8HalricCh08NeverDoubled == 1);
        EXPECT(sOrig8HalricCh08SurvivesTwoCounters == 1);

        ComputeProductionBattleStats(halric, 1, foe, 1, &aBu, &tBu);
        sOrig8HalricCh08SteelSingleDmg = aBu.battleAttack - tBu.battleDefense;
        sOrig8HalricCh08SteelHitPct    = aBu.battleEffectiveHitRate;
        ComputeProductionBattleStats(halric, 1, fortFoe, 1, &aBu, &tBu);
        sOrig8HalricCh08SteelNeverDoubled = (tBu.battleSpeed - aBu.battleSpeed < 4) ? 1 : 0;
        counterDmg = (tBu.battleAttack > aBu.battleDefense) ? (tBu.battleAttack - aBu.battleDefense) : 0;
        sOrig8HalricCh08SteelSurvivesTwoCounters = (counterDmg * 2 < halric->maxHP) ? 1 : 0;
        EXPECT(sOrig8HalricCh08SteelSingleDmg >= 19);
        EXPECT(sOrig8HalricCh08SteelHitPct >= 65);
        EXPECT(sOrig8HalricCh08SteelNeverDoubled == 1);
        EXPECT(sOrig8HalricCh08SteelSurvivesTwoCounters == 1);
    }

    sUseControlledRn = savedControlled;
}

int main(void)
{
    u32 anchorGold[8] = { 0 };
    int f;

    RunTestEconomyAndTradeoffs(anchorGold);
    RunTestDifficultyAnchors(anchorGold);
    RunTestDifficultyClearableAndFiniteReinforcements();
    RunTestNoGrindPolicyAndExpBudget();
    RunLegalTurnClearabilitySuite();
    RunTestShops();
    RunTestPromotions();
    RunTestBalanceEarlyViabilityJagenAndDrus();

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
        "  \"boss_dream_terrain_id\": %d,\n"
        "  \"boss_dream_terrain_avoid\": %d,\n"
        "  \"boss_dream_terrain_def\": %d,\n"
        "  \"boss_dream_non_legendary_min_hit\": %d,\n"
        "  \"boss_dream_non_legendary_min_dmg\": %d,\n"
        "  \"ch08_krahl_fought_before_clear\": %s,\n"
        "  \"ch08_postclear_rewards_deferred\": %s,\n"
        "  \"difficulty_chapter_runs\": %d,\n"
        "  \"easy_boss_bug_neg_controls_verified\": %d,\n"
        "  \"reinforcement_spawners_verified\": %d,\n"
        "  \"story_map_chapters_verified\": %d,\n"
        "  \"linear_transitions_verified\": %d,\n"
        "  \"optional_branches_verified\": %d,\n"
        "  \"mnc2_neg_controls_verified\": %d,\n"
        "  \"mandatory_enemy_count\": %d,\n"
        "  \"mandatory_boss_count\": %d,\n"
        "  \"no_grind_combat_exp\": %d,\n"
        "  \"no_grind_staff_exp\": %d,\n"
        "  \"no_grind_exp_budget\": %d,\n"
        "  \"no_grind_heals_executed\": %d,\n"
        "  \"no_grind_hp_lost_total\": %d,\n"
        "  \"no_grind_hp_levelup_gap_total\": %d,\n"
        "  \"no_grind_hp_healed_total\": %d,\n"
        "  \"no_grind_weapon_uses_consumed\": %d,\n"
        "  \"no_grind_staff_uses_consumed\": %d,\n"
        "  \"no_grind_gold_spent\": %u,\n"
        "  \"no_grind_gold_remaining\": %u,\n"
        "  \"no_grind_anchor_bands_reached\": %d,\n"
        "  \"no_grind_deploy_cap_chapters_enforced\": %d,\n"
        "  \"no_grind_ch09_prebattle_deployed\": %d,\n"
        "  \"no_grind_bench_exclusion_neg_verified\": %s,\n"
        "  \"no_grind_misses_observed\": %d,\n"
        "  \"no_grind_hp_drain_hits_observed\": %d,\n"
        "  \"no_grind_miss_control_verified\": %s,\n"
        "  \"no_grind_nosferatu_drain_control_verified\": %s,\n"
        "  \"resource_budget_sim_passed\": %s,\n"
        "  \"legal_turn_clearability_passed\": %s,\n"
        "  \"legal_turn_chapters_cleared\": %d,\n"
        "  \"legal_turn_total_turns\": %d,\n"
        "  \"legal_turn_player_actions\": %d,\n"
        "  \"legal_turn_enemy_phase_actions\": %d,\n"
        "  \"legal_turn_enemy_phase_combats\": %d,\n"
        "  \"legal_turn_enemy_staff_casts\": %d,\n"
        "  \"legal_turn_enemy_status_staff_hits\": %d,\n"
        "  \"legal_turn_turn_events_fired\": %d,\n"
        "  \"legal_turn_ch16_fissures_opened\": %s,\n"
        "  \"legal_turn_heals_executed\": %d,\n"
        "  \"legal_turn_restores_executed\": %d,\n"
        "  \"legal_turn_status_skipped_turns\": %d,\n"
        "  \"legal_turn_terrain_heals_applied\": %d,\n"
        "  \"legal_turn_terrain_hp_restored\": %d,\n"
        "  \"legal_turn_chests_opened\": %d,\n"
        "  \"legal_turn_hp_drain_hits_observed\": %d,\n"
        "  \"legal_turn_teleport_violations\": %d,\n"
        "  \"legal_turn_double_action_violations\": %d,\n"
        "  \"legal_turn_range_violations\": %d,\n"
        "  \"legal_turn_secondary_weapon_control_verified\": %s,\n"
        "  \"legal_turn_exposed_escort_rejected\": %s,\n"
        "  \"legal_turn_regen_neg_control_verified\": %s,\n"
        "  \"legal_turn_sleep_control_verified\": %s,\n"
        "  \"legal_turn_restore_control_verified\": %s,\n"
        "  \"legal_turn_blocked_route_rejected\": %s,\n"
        "  \"legal_turn_blocked_route_controls_verified\": %d,\n"
        "  \"legal_turn_ballista_control_verified\": %s,\n"
        "  \"legal_turn_enemy_ballista_shots\": %d,\n"
        "  \"no_grind_sim_passed\": %s,\n"
        "  \"no_grind_strip_healing_neg_control_failed\": %s,\n"
        "  \"no_grind_strip_healing_fail_reason\": \"%s\",\n"
        "  \"no_grind_strip_gold_neg_control_failed\": %s,\n"
        "  \"no_grind_strip_gold_fail_reason\": \"%s\",\n"
        "  \"no_grind_unkillable_neg_control_failed\": %s,\n"
        "  \"no_grind_unkillable_fail_reason\": \"%s\",\n"
        "  \"no_grind_unkillable_combat_exp\": %d,\n"
        "  \"no_grind_strip_weapons_neg_control_failed\": %s,\n"
        "  \"no_grind_strip_weapons_fail_reason\": \"%s\",\n"
        "  \"no_grind_chests_opened\": %d,\n"
        "  \"no_grind_lockpick_uses_consumed\": %d,\n"
        "  \"no_grind_chest_key_uses_consumed\": %d,\n"
        "  \"no_grind_chest_key_gold_spent\": %u,\n"
        "  \"no_grind_ch04_separate_route_verified\": %s,\n"
        "  \"chest_missing_registration_neg_controls_verified\": %s,\n"
        "  \"no_grind_no_key_opener_neg_controls_verified\": %s,\n"
        "  \"no_grind_strip_keys_neg_control_failed\": %s,\n"
        "  \"no_grind_strip_keys_chests_opened\": %d,\n"
        "  \"no_grind_strip_keys_gold_lost\": %u,\n"
        "  \"no_grind_strip_keys_fail_reason\": \"%s\",\n"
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
        sBossDreamTerrainId,
        sBossDreamTerrainAvoid,
        sBossDreamTerrainDef,
        sDreamNonLegendaryMinHit,
        sDreamNonLegendaryMinDmg,
        sCh08KrahlFoughtBeforeClear ? "true" : "false",
        sCh08PostClearRewardsDeferred ? "true" : "false",
        sDifficultyChapterRuns,
        sEasyBossBugNegControlsVerified,
        sReinforcementSpawnersVerified,
        sStoryMapChaptersVerified,
        sLinearTransitionsVerified,
        sOptionalBranchesVerified,
        sMnc2NegControlsVerified,
        sMandatoryEnemyCount,
        sMandatoryBossCount,
        sNoGrindCombatExp,
        sNoGrindStaffExp,
        sTotalNoGrindExpBudget,
        sNoGrindHealsExecuted,
        sNoGrindHpLostTotal,
        sNoGrindHpLevelUpGapTotal,
        sNoGrindHpHealedTotal,
        sNoGrindWeaponUsesConsumed,
        sNoGrindStaffUsesConsumed,
        sNoGrindGoldSpent,
        sNoGrindGoldRemaining,
        sNoGrindAnchorBandsReached,
        sNoGrindDeployCapChaptersEnforced,
        sNoGrindCh09PreBattleDeployed,
        sNoGrindBenchExclusionNegVerified ? "true" : "false",
        sNoGrindMissesObserved,
        sNoGrindHpDrainHitsObserved,
        sNoGrindMissControlVerified ? "true" : "false",
        sNoGrindNosferatuDrainControlVerified ? "true" : "false",
        sResourceBudgetSimPassed ? "true" : "false",
        sLegalTurnClearabilityPassed ? "true" : "false",
        sLegalTurnChaptersCleared,
        sLegalTurnTotalTurns,
        sLegalTurnPlayerActions,
        sLegalTurnEnemyPhaseActions,
        sLegalTurnEnemyPhaseCombats,
        sLegalTurnEnemyStaffCasts,
        sLegalTurnEnemyStatusStaffHits,
        sLegalTurnTurnEventsFired,
        sLegalTurnCh16FissuresOpened ? "true" : "false",
        sLegalTurnHealsExecuted,
        sLegalTurnRestoresExecuted,
        sLegalTurnStatusSkippedTurns,
        sLegalTurnTerrainHealsApplied,
        sLegalTurnTerrainHpRestored,
        sLegalTurnChestsOpened,
        sLegalTurnHpDrainHitsObserved,
        sLegalTurnTeleportViolations,
        sLegalTurnDoubleActionViolations,
        sLegalTurnRangeViolations,
        sLegalTurnSecondaryWeaponControlVerified ? "true" : "false",
        sLegalTurnExposedEscortRejected ? "true" : "false",
        sLegalTurnRegenNegControlVerified ? "true" : "false",
        sLegalTurnSleepControlVerified ? "true" : "false",
        sLegalTurnRestoreControlVerified ? "true" : "false",
        sLegalTurnBlockedRouteRejected ? "true" : "false",
        sLegalTurnBlockedRouteControlsVerified,
        sLegalTurnBallistaControlVerified ? "true" : "false",
        sLegalTurnEnemyBallistaShots,
        sNoGrindSimPassed ? "true" : "false",
        sNoGrindStripHealingNegFailed ? "true" : "false",
        sNoGrindStripHealingReason,
        sNoGrindStripGoldNegFailed ? "true" : "false",
        sNoGrindStripGoldReason,
        sNoGrindUnkillableNegFailed ? "true" : "false",
        sNoGrindUnkillableReason,
        sNoGrindUnkillableCombatExp,
        sNoGrindStripWeaponsNegFailed ? "true" : "false",
        sNoGrindStripWeaponsReason,
        sNoGrindChestsOpened,
        sNoGrindLockpickUsesConsumed,
        sNoGrindChestKeyUsesConsumed,
        sNoGrindChestKeyGoldSpent,
        sNoGrindCh04SeparateRouteVerified ? "true" : "false",
        sChestMissingRegistrationNegControlsVerified ? "true" : "false",
        sNoGrindNoKeyOpenerNegControlsVerified ? "true" : "false",
        sNoGrindStripKeysNegFailed ? "true" : "false",
        sNoGrindStripKeysChestsOpened,
        sNoGrindStripKeysGoldLost,
        sNoGrindStripKeysReason,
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
        "  \"missing_promo_reward_neg_control_failed\": %s,\n"
        "  \"balance_early_combat\": {\n"
        "    \"seeds_tested\": %d,\n"
        "    \"amelia_ch00_easy\": {\n"
        "      \"zero_as_penalty\": %s,\n"
        "      \"always_doubles\": %s,\n"
        "      \"never_doubled\": %s,\n"
        "      \"min_hit_pct\": %d,\n"
        "      \"min_double_dmg\": %d,\n"
        "      \"max_counter_dmg\": %d\n"
        "    },\n"
        "    \"duessel_steel_sword_chip\": {\n",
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
        sMissingPromoRewardNegFailed ? "true" : "false",
        sBalanceSeedsTested,
        sBalanceAmeliaEasyZeroAsPenalty ? "true" : "false",
        sBalanceAmeliaEasyAlwaysDoubles ? "true" : "false",
        sBalanceAmeliaEasyNeverDoubled ? "true" : "false",
        sBalanceAmeliaEasyMinHit,
        sBalanceAmeliaEasyMinDoubleDmg,
        sBalanceAmeliaEasyMaxCounterDmg);
    for (f = 0; f < BALANCE_CHIP_ROW_COUNT; f++)
    {
        printf(
            "      \"%s\": {\"min_hp\": %d, \"max_hp\": %d, \"min_rem_hp\": %d, "
            "\"max_rem_hp\": %d, \"max_atk_hits\": %d, \"max_counter_dmg\": %d}%s\n",
            sBalanceChipRows[f].key,
            sBalanceChipRows[f].minHp,
            sBalanceChipRows[f].maxHp,
            sBalanceChipRows[f].minRemHp,
            sBalanceChipRows[f].maxRemHp,
            sBalanceChipRows[f].maxAtkHits,
            sBalanceChipRows[f].maxCounterDmg,
            (f + 1 < BALANCE_CHIP_ROW_COUNT) ? "," : "");
    }
    printf(
        "    },\n"
        "    \"ch02_drus_throne_combat\": {\n"
        "      \"throne_def_bonus\": %d,\n"
        "      \"throne_heal_per_turn\": %d,\n"
        "      \"amelia_heavy_spear_as\": %d,\n"
        "      \"drus_as\": %d,\n"
        "      \"amelia_single_dmg\": %d,\n"
        "      \"unassisted_amelia_killed_by_counters\": %s,\n"
        "      \"throne_heal_survives_second_unassisted_hit\": %s,\n"
        "      \"odo_then_amelia_same_phase_killed\": %s,\n"
        "      \"odo_relay_adjacent_verified\": %s,\n"
        "      \"odo_end_hp\": %d,\n"
        "      \"amelia_end_hp_odo_combo\": %d,\n"
        "      \"duessel_chip_turns\": %d,\n"
        "      \"duessel_enemy_phase_attacks\": %d,\n"
        "      \"duessel_throne_healed_total\": %d,\n"
        "      \"duessel_end_hp\": %d,\n"
        "      \"duessel_then_amelia_killed\": %s,\n"
        "      \"amelia_end_hp_duessel_combo\": %d\n"
        "    },\n"
        "    \"original8_join_combat\": {\n"
        "      \"vera_ch05_fire_single_dmg\": %d,\n"
        "      \"vera_ch05_fire_doubles\": %s,\n"
        "      \"vera_ch05_thunder_single_dmg\": %d,\n"
        "      \"vera_ch05_thunder_zero_as_penalty\": %s,\n"
        "      \"vera_prefixed_neg_single_dmg\": %d,\n"
        "      \"vera_prefixed_neg_doubles\": %s,\n"
        "      \"halric_ch08_single_dmg\": %d,\n"
        "      \"halric_ch08_hit_pct\": %d,\n"
        "      \"halric_ch08_never_doubled\": %s,\n"
        "      \"halric_ch08_survives_two_counters\": %s,\n"
        "      \"halric_ch08_steel_single_dmg\": %d,\n"
        "      \"halric_ch08_steel_hit_pct\": %d,\n"
        "      \"halric_ch08_steel_never_doubled\": %s,\n"
        "      \"halric_ch08_steel_survives_two_counters\": %s\n"
        "    }\n"
        "  }\n"
        "}\n",
        sBalanceDrusThroneDefBonus,
        sBalanceDrusThroneHealPerTurn,
        sBalanceDrusAmeliaUnassistedAs,
        sBalanceDrusAs,
        sBalanceDrusAmeliaSingleDmg,
        sBalanceDrusAmeliaUnassistedKilled ? "true" : "false",
        sBalanceDrusThroneHealSurvivesSecondHit ? "true" : "false",
        sBalanceDrusOdoAmeliaSamePhaseKilled ? "true" : "false",
        sBalanceDrusOdoRelayAdjacentVerified ? "true" : "false",
        sBalanceDrusOdoEndHp,
        sBalanceDrusAmeliaEndHpOdoCombo,
        sBalanceDrusDuesselChipTurns,
        sBalanceDrusDuesselEnemyPhaseAttacks,
        sBalanceDrusDuesselThroneHealedTotal,
        sBalanceDrusDuesselEndHp,
        sBalanceDrusDuesselAmeliaKilled ? "true" : "false",
        sBalanceDrusAmeliaEndHpDuesselCombo,
        sOrig8VeraFireSingleDmg,
        sOrig8VeraFireDoubles ? "true" : "false",
        sOrig8VeraThunderSingleDmg,
        sOrig8VeraThunderZeroAsPenalty ? "true" : "false",
        sOrig8VeraPrefixedNegSingleDmg,
        sOrig8VeraPrefixedNegDoubles ? "true" : "false",
        sOrig8HalricCh08SingleDmg,
        sOrig8HalricCh08HitPct,
        sOrig8HalricCh08NeverDoubled ? "true" : "false",
        sOrig8HalricCh08SurvivesTwoCounters ? "true" : "false",
        sOrig8HalricCh08SteelSingleDmg,
        sOrig8HalricCh08SteelHitPct,
        sOrig8HalricCh08SteelNeverDoubled ? "true" : "false",
        sOrig8HalricCh08SteelSurvivesTwoCounters ? "true" : "false");
    return 0;
}
