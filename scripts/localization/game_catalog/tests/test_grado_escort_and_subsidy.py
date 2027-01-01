"""Host behavioral and bytecode regression tests for TC-GRADO-ESCORT-SUBSIDY-001 (#703).

Exercises:
  1. Real compiled providers/cp_script.c::AiTryExecScriptB / GradoAi_DecideEscortMove,
     providers/cp_data.c::gGreenAiEscapePoints, providers/cp_perform.c::AiEscapeAction,
     and src/bmidoten.c movement/pathfinding against real committed CH11.mar, CH15.mar,
     and CH16.mar terrain maps + real data_movecost.c:
       - CH-11 Grain Wagons advance safely east avoiding stationary Krahl's Steel Axe
         and Longbow (range 2-3), cross the river bridge (9,6) once cleared, enter the
         eastern ration depot (18,6) via AI_ACTION_ESCAPE (facing 5) so (18,6) stays
         unobstructed for Amelia's Seize, deliver cleanly from (17,6) when Amelia
         already stands on (18,6), and record EVFLAG_TMP(22) + GRADO_FLAG_CH11_GRAIN_SAFE
         so GradoCh11_IsConvoyLost() stays FALSE.
       - CH-11 pre-fix negative control: AI_B_03 leaves the wagon stationary.
       - CH-15 Rausten Envoy advances through the southern temple entrance (15,11)->(15,10)
         into temple hall (14..16,4..6) while avoiding hostile weapon threat, stays alive
         on the map (AI_ACTION_NONE, never escapes), keeps throne (15,5) clear for Seize,
         and steps off (15,5) if placed there.
       - CH-16 Evacuee squads march west to (1,4..8), escape off the western edge
         (FACING_LEFT), and increment GRADO_FLAG_CH16_EVAC to 3 via real AiEscapeAction.
  2. Real gcc -E preprocessed EventScr bytecode audit proving all 3 opening/post-prep
     automatic gold grants (CH-02, CH-11, CH-16) display their narrative explanation
     TEXTSHOW strictly inside their BEQ-guarded claim block immediately before
     GIVEITEMTOMAIN, plus CH-11 delivery notice wiring and negative controls.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
GRADO = ROOT / "examples/restoration-of-grado"

sys.path.insert(0, str(GRADO / "wiki"))
from data_loader import load_game_data  # noqa: E402


TERRAIN_NAME_TO_ID_RE = re.compile(r"^\s*(TERRAIN_[A-Z0-9_]+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)")


def _load_terrain_ids() -> dict[str, int]:
    out: dict[str, int] = {}
    for line in (ROOT / "include/constants/terrains.h").read_text(encoding="utf-8").splitlines():
        m = TERRAIN_NAME_TO_ID_RE.match(line)
        if m:
            out[m.group(1)] = int(m.group(2), 0)
    return out


def _format_c_terrain_array(name: str, grid: list[list[str]], tid: dict[str, int]) -> str:
    h = len(grid)
    w = len(grid[0])
    rows = []
    for y in range(h):
        vals = ", ".join(str(tid[t]) for t in grid[y])
        rows.append(f"    {{ {vals} }},")
    return f"static const u8 {name}[{h}][{w}] = {{\n" + "\n".join(rows) + "\n};\n"


HOST_HARNESS_C = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "global.h"
#include "bmidoten.h"
#include "bmitem.h"
#include "bmmap.h"
#include "bmmind.h"
#include "bmphase.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "cp_data.h"
#include "cp_perform.h"
#include "cp_script.h"
#include "cp_utility.h"
#include "event.h"
#include "eventinfo.h"
#include "mu.h"
#include "popup.h"
#include "uimenu.h"
#include "worldmap.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/terrains.h"

#include "examples/restoration-of-grado/include/grado_campaign_state.h"
#include "examples/restoration-of-grado/include/grado_roster.h"

/* Real committed CH11, CH15, CH16 terrain grids injected by the Python test driver. */
#include "grado_test_maps.h"

struct CpPerformProc;
extern s8 AiEscapeAction(struct CpPerformProc * proc);
extern s8 AiTryExecScriptB(void);

u8 ** gWorkingBmMap;
u8 gWorkingTerrainMoveCosts[TERRAIN_COUNT];
struct MovMapFillStateExt gMovMapFillStPool1[0x400];
struct MovMapFillStateExt gMovMapFillStPool2[0x400];
struct MovMapFillState gMovMapFillState;

void CallARM_FillMovementMap(void)
{
    int usePool1AsSrc = 1;

    for (;;)
    {
        struct MovMapFillStateExt * cur;

        if (usePool1AsSrc)
        {
            gMovMapFillState.src = gMovMapFillStPool1;
            gMovMapFillState.dst = gMovMapFillStPool2;
        }
        else
        {
            gMovMapFillState.src = gMovMapFillStPool2;
            gMovMapFillState.dst = gMovMapFillStPool1;
        }

        if (gMovMapFillState.src->connexion == 4)
            break;

        cur = gMovMapFillState.src;
        while (cur->connexion != 4)
        {
            gMovMapFillState.src = cur;
            if (cur->xPos > 0 && cur->connexion != 1)
                MapFloodCoreStepThumb(0, -1, 0);
            if (cur->xPos + 1 < gBmMapSize.x && cur->connexion != 0)
                MapFloodCoreStepThumb(1, +1, 0);
            if (cur->yPos > 0 && cur->connexion != 3)
                MapFloodCoreStepThumb(2, 0, -1);
            if (cur->yPos + 1 < gBmMapSize.y && cur->connexion != 2)
                MapFloodCoreStepThumb(3, 0, +1);
            cur++;
        }
        gMovMapFillState.dst->connexion = 4;
        usePool1AsSrc = !usePool1AsSrc;
    }
}

u8 * GetChapterFlagBits(void) { return gChapterFlagBits; }
int GetChapterFlagBitsSize(void) { return 0x40; }
u8 * GetPermanentFlagBits(void) { return gPermanentFlagBits; }
int GetPermanentFlagBitsSize(void) { return 0x40; }
bool CheckPermanentFlagFrom(int flag, void * buf)
{
    const u8 * bytes = (const u8 *)buf;
    if (flag < 0x65) return false;
    return (bytes[(flag - 0x65) >> 3] & (1u << ((flag - 0x65) & 7))) != 0;
}

#define EXPECT(cond) do { \
    if (!(cond)) { \
        fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #cond); \
        exit(1); \
    } \
} while (0)

/* Minimal global GBA battle-map state backing real src/bmidoten.c & providers/cp_script.c. */
struct PlaySt gPlaySt;
struct Vec2 gBmMapSize;
struct Unit * gActiveUnit;
u8 gActiveUnitId;
struct ActionData gActionData;
struct AiState gAiState;
u32 gEventSlots[EVENT_SLOT_COUNT];
u8 gPermanentFlagBits[0x40];
u8 gChapterFlagBits[0x40];
struct GMapData gGMData;
static int sHealHijackCount = 0;

static u8 sTerrainBuf[32][32];
static u8 sUnitBuf[32][32];
static u8 sMoveBuf[32][32];
static u8 sRangeBuf[32][32];
static u8 sOtherBuf[32][32];
static u8 sFogBuf[32][32];

static u8 * sTerrainRows[32];
static u8 * sUnitRows[32];
static u8 * sMoveRows[32];
static u8 * sRangeRows[32];
static u8 * sOtherRows[32];
static u8 * sFogRows[32];

u8 ** gBmMapTerrain = sTerrainRows;
u8 ** gBmMapUnit = sUnitRows;
u8 ** gBmMapMovement = sMoveRows;
u8 ** gBmMapRange = sRangeRows;
u8 ** gBmMapOther = sOtherRows;
u8 ** gBmMapFog = sFogRows;

struct Unit gUnitArrayBlue[62];
struct Unit gUnitArrayGreen[20];
struct Unit gUnitArrayRed[50];
struct Unit gUnitArrayPurple[5];

static struct CharacterData sChars[256];
static struct ClassData sClasses[256];
static int sMuActive = 0;

struct Unit * GetUnit(int id)
{
    int faction = id & 0xC0;
    int idx = (id & 0x3F) - 1;
    if (idx < 0)
        return NULL;
    if (faction == FACTION_BLUE && idx < 62) return &gUnitArrayBlue[idx];
    if (faction == FACTION_GREEN && idx < 20) return &gUnitArrayGreen[idx];
    if (faction == FACTION_RED && idx < 50) return &gUnitArrayRed[idx];
    if (faction == FACTION_PURPLE && idx < 5) return &gUnitArrayPurple[idx];
    return NULL;
}

struct Unit * GetUnitFromCharId(int charId)
{
    int i;
    for (i = 1; i < 0xC0; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && u->pCharacterData->number == charId)
            return u;
    }
    return NULL;
}

const struct CharacterData * GetCharacterData(int charId) { return &sChars[charId & 0xFF]; }
const struct ClassData * GetClassData(int classId) { return &sClasses[classId & 0xFF]; }

s8 AreUnitsAllied(int a, int b)
{
    int fa = a & 0xC0;
    int fb = b & 0xC0;
    if (fa == fb)
        return 1;
    if ((fa == FACTION_BLUE && fb == FACTION_GREEN) || (fa == FACTION_GREEN && fb == FACTION_BLUE))
        return 1;
    return 0;
}

s8 IsAllegianceAllied(int a, int b) { return AreUnitsAllied(a, b); }

const s8 * GetUnitMovementCost(struct Unit * unit)
{
    if (unit != NULL && unit->pClassData != NULL && unit->pClassData->pMovCostTable[0] != NULL)
        return unit->pClassData->pMovCostTable[0];
    return TerrainTable_MovCost_CommonT1Normal;
}

void BmMapFill(u8 ** map, int val)
{
    int x, y;
    for (y = 0; y < gBmMapSize.y; y++)
        for (x = 0; x < gBmMapSize.x; x++)
            map[y][x] = (u8)val;
}

s8 CanUnitUseWeapon(struct Unit * unit, int item)
{
    u8 idx = ITEM_INDEX(item);
    (void)unit;
    if (idx == ITEM_AXE_STEEL || idx == ITEM_BOW_LONGBOW || idx == ITEM_BOW_STEEL
        || idx == ITEM_AXE_SILVER || idx == ITEM_MONSTER_ROTTENCLW || idx == ITEM_DARK_FENRIR
        || idx == ITEM_DARK_NOSFERATU || idx == ITEM_LANCE_SILVER || idx == ITEM_AXE_BATTLEAXE)
        return 1;
    return 0;
}

int GetItemMinRange(int item)
{
    u8 idx = ITEM_INDEX(item);
    if (idx == ITEM_BOW_LONGBOW || idx == ITEM_BOW_STEEL)
        return 2;
    if (idx == ITEM_DARK_FENRIR)
        return 3;
    return 1;
}

int GetItemMaxRange(int item)
{
    u8 idx = ITEM_INDEX(item);
    if (idx == ITEM_BOW_LONGBOW)
        return 3;
    if (idx == ITEM_BOW_STEEL || idx == ITEM_DARK_NOSFERATU)
        return 2;
    if (idx == ITEM_DARK_FENRIR)
        return 10;
    return 1;
}

int GetUnitWeaponReachBits(struct Unit * unit, int itemSlot) { (void)unit; (void)itemSlot; return 0; }
int GetItemReachBits(int item) { (void)item; return 0; }
int GetUnitFogViewRange(struct Unit * unit) { (void)unit; return 3; }
struct Trap * GetTrap(int id) { (void)id; return NULL; }

/* Event / Flag / State runtime stubs required by ch11/ch15/ch16 + cp_perform. */
void SetFlag(int flag)
{
    if (flag <= 0) return;
    if (flag < 0x65) gChapterFlagBits[(flag - 1) >> 3] |= (u8)(1u << ((flag - 1) & 7));
    else gPermanentFlagBits[(flag - 0x65) >> 3] |= (u8)(1u << ((flag - 0x65) & 7));
}
void ClearFlag(int flag)
{
    if (flag <= 0) return;
    if (flag < 0x65) gChapterFlagBits[(flag - 1) >> 3] &= (u8)~(1u << ((flag - 1) & 7));
    else gPermanentFlagBits[(flag - 0x65) >> 3] &= (u8)~(1u << ((flag - 1) & 7));
}
s8 CheckFlag(int flag)
{
    if (flag <= 0) return 0;
    if (flag < 0x65) return (gChapterFlagBits[(flag - 1) >> 3] & (1u << ((flag - 1) & 7))) != 0;
    return (gPermanentFlagBits[(flag - 0x65) >> 3] & (1u << ((flag - 0x65) & 7))) != 0;
}

struct LCDControlBuffer gLCDControlBuffer;
void ClearUnit(struct Unit * u) { if (u) memset(u, 0, sizeof(*u)); }
void SetCursorMapPosition(int x, int y) { gPlaySt.xCursor = x; gPlaySt.yCursor = y; }
void SetBlendConfig(u16 a, u8 b, u8 c, u8 d) { (void)a;(void)b;(void)c;(void)d; }
struct MenuProc * StartMenu(const struct MenuDef * d, ProcPtr p) { (void)d;(void)p; return NULL; }
u8 MenuAlwaysEnabled(const struct MenuItemDef * d, int n) { (void)d;(void)n; return 1; }
EventListScr EventScr_CommonPrep[1] = { 0 };
EventScr EventScr_GameOver[1] = { 0 };
void Grado_RefreshMapUnits(void) {}
int GradoM4_LoadEnemyUnits(const struct UnitDefinition * defs, u8 ch) { (void)ch; LoadUnits(defs); return 1; }
void Grado_SlotCIsUnitVisibleOnMap(void) { gEventSlots[EVT_SLOT_C] = 1; }
int GradoCh04_RecordAutonomousCivilianEscape(u8 pid) { (void)pid; return 1; }
bool MuExistsActive(void) { return sMuActive != 0; }

/* Real FE8 AiUpdateGetUnitIsHealing + heal-point probe exercising gAI3HealingThresholdTable
 * through real src/cp_decide.c::AiDecideMain -> DecideHealOrEscape. */
s8 AiUpdateGetUnitIsHealing(struct Unit * unit)
{
    u16 hpPct = (u16)((unit->curHP * 100) / (unit->maxHP > 0 ? unit->maxHP : 1));
    const struct AiHealThreshold * thr = &gAI3HealingThresholdTable[unit->ai_config & AI_UNIT_CONFIG_HEALTHRESHOLD_MASK];
    if (unit->aiFlags & AI_UNIT_FLAG_0)
    {
        if (thr->exitThreshold > hpPct)
            return 1;
        unit->aiFlags &= ~AI_UNIT_FLAG_0;
        return 0;
    }
    if (thr->enterThreshold > hpPct)
    {
        unit->aiFlags |= AI_UNIT_FLAG_0;
        return 1;
    }
    return 0;
}

bool AiTryHealSelf(void) { return false; }

s8 AiTryGetNearestHealPoint(struct Vec2 * out)
{
    int x, y;
    for (y = 0; y < gBmMapSize.y; y++)
    {
        for (x = 0; x < gBmMapSize.x; x++)
        {
            if (gBmMapTerrain[y][x] == TERRAIN_FORT)
            {
                sHealHijackCount++;
                out->x = (s16)x;
                out->y = (s16)y;
                return 1;
            }
        }
    }
    return 0;
}

void AiTryActionAfterMove(void) {}
void AiTryDanceOrStealAfterMove(void) {}
void AiDecisionMaker_AiScript1(void) { AiTryExecScriptA(); }
void AiDecisionMaker_AiScript2(void) { AiTryExecScriptB(); }
void AiDecisionMaker_HealEscape(void) {}
void AiDecisionMaker_SpecialItems(void) {}
void AiDecisionMaker_Berserk(void) {}
void AiDecisionMaker_Pick(void) {}
s8 AiTryCombat(void) { return 0; }
s8 AiTryRefreshOrStealAfterMove(void) { return 0; }
void StartAiPerform(ProcPtr p) { (void)p; }
void BmMapInit(void * b, u8 *** m, int w, int h) { (void)b;(void)m;(void)w;(void)h; }
void WriteSuspendSave(int id) { (void)id; }
void CpuFastSet(const void * s, void * d, u32 c) { (void)s;(void)d;(void)c; }
void UpdatePlayMapMusic(void) {}
s8 IsChapterPlayable(void) { return 1; }
struct ProcCmd gProcScr_E_PHASE[1];
struct Trap * GetRiddenBallistaAt(int x, int y) { (void)x;(void)y; return NULL; }

s8 AiTryDoStaff(s8(*f)(struct Unit*)) { (void)f; return 0; }
s8 AiTryMoveTowardsEscape(void) { return 0; }
/* Real production src/cp_battle.c, src/cp_utility.c, and src/cpextra_80407F0.c are linked directly below;
 * provide only unrelated battle-sim / ballista / phase / item helpers so CharStoreAI, AiUpdateNoMoveFlag,
 * AiAttemptOffensiveAction, and AiTryMoveTowards execute unmodified production FE8 code. */
struct BattleUnit gBattleActor;
struct BattleUnit gBattleTarget;
static u8 sHiddenBuf[32][32];
static u8 * sHiddenRows[32];
u8 ** gBmMapHidden = sHiddenRows;
int Div(int a, int b) { return b ? (a / b) : 0; }
int GetCurrentPhase(void) { return gPlaySt.faction; }
s8 AiCheckDangerAt(int x, int y, u8 maxDanger) { (void)x;(void)y;(void)maxDanger; return 1; }
s8 CanUnitUseStaff(struct Unit * u, int item) { (void)u;(void)item; return 0; }
int GetItemUseEffect(int item) { (void)item; return 0; }
int GetItemIndex(int item) { return item & 0xFF; }
int GetItemAttributes(int item) { (void)item; return IA_WEAPON; }
int GetUnitPower(struct Unit * u) { return u ? u->pow : 5; }
void BattleGenerateSimulation(struct Unit * actor, struct Unit * target, int x, int y, int itemSlot)
{
    memset(&gBattleActor, 0, sizeof(gBattleActor));
    memset(&gBattleTarget, 0, sizeof(gBattleTarget));
    gBattleActor.unit = *actor;
    gBattleActor.unit.xPos = (s8)x;
    gBattleActor.unit.yPos = (s8)y;
    gBattleActor.weapon = (itemSlot >= 0 && itemSlot < UNIT_ITEM_COUNT) ? actor->items[itemSlot] : actor->items[0];
    gBattleActor.battleAttack = 15;
    gBattleActor.battleDefense = 5;
    gBattleActor.battleEffectiveHitRate = 85;
    gBattleTarget.unit = *target;
    gBattleTarget.weapon = target->items[0];
    gBattleTarget.battleAttack = 8;
    gBattleTarget.battleDefense = 3;
    gBattleTarget.battleEffectiveHitRate = 70;
}
void BattleGenerateBallistaSimulation(struct Unit * actor, struct Unit * target, int x, int y)
{
    BattleGenerateSimulation(actor, target, x, y, 0);
}
u16 GetBallistaItemAt(int x, int y) { (void)x;(void)y; return 0; }
s8 UnitHasMagicRank(struct Unit * u) { (void)u; return 0; }
int GetUnitItemCount(struct Unit * u)
{
    int i, n = 0;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
        if (u->items[i] != 0)
            n++;
    return n;
}
u16 GetUnitEquippedWeapon(struct Unit * u) { return u ? u->items[0] : 0; }
int NextRN_N(int max) { (void)max; return 0; }
int GetItemMight(int item) { (void)item; return 5; }
int GetItemType(int item) { (void)item; return ITYPE_AXE; }
int GetOffensiveStaffAccuracy(struct Unit * a, struct Unit * t) { (void)a;(void)t; return 0; }
s8 AiCountEnemyInRangeOrTryMoveToSpecificPosition(const void * p) { (void)p; return 0; }
s8 AiFunc_RestartDecisionState(const void * p) { (void)p; return 0; }
s8 AiFunc_CountEnemiesInRange(const void * p) { (void)p; return 0; }
s8 AiFunc_StoreAiCounter(const void * p) { (void)p; return 0; }
s8 AiFunc_FindLeaderCombatTarget(const void * p) { (void)p; return 0; }
s8 AiFunc_AttackStoredTargetOrMoveToward(const void * p) { (void)p; return 0; }
s8 AiFunc_TryHealStaffByChance(const void * p) { (void)p; return 0; }
s8 AiFunc_TrySpecialItemsByChance(const void * p) { (void)p; return 0; }
s8 AiFunc_CheckUnitInBoundingBox(const void * p) { (void)p; return 0; }
s8 AiFunc_MoveTowardsInputPosition(const void * p) { (void)p; return 0; }
struct UnitDefinition gUnitDefSumDK[1];

/* Unused cp_perform.c symbols (split by --gc-sections, declared only if needed). */
struct ProcCmd gProcScr_CamMove[1];
struct ProcCmd gMusicProc3Script[1];
struct KeyStatusBuffer * gKeyStatusPtr = NULL;
void PutMapCursor(int x, int y, int k) { (void)x;(void)y;(void)k; }
void Proc_Break(ProcPtr p) { (void)p; }
ProcPtr Proc_StartBlocking(const struct ProcCmd * s, ProcPtr p) { (void)s;(void)p; return NULL; }
ProcPtr Proc_Find(const struct ProcCmd * s) { (void)s; return NULL; }
void Proc_Goto(ProcPtr p, int l) { (void)p;(void)l; }
void StartMapSongBgm(void) {}
s8 EnsureCameraOntoPosition(ProcPtr p, int x, int y) { (void)p;(void)x;(void)y; return 0; }
void UnitBeginAction(struct Unit * u) { (void)u; }
void HideUnitSprite(struct Unit * u) { (void)u; }
u8 gWorkingMovementScript[0x40];
struct MuProc * StartMu(struct Unit * u) { (void)u; return NULL; }
void SetAutoMuDefaultFacing(void) {}
void SetAutoMuMoveScript(const u8 s[MOVE_CMD_MAX_COUNT]) { (void)s; }
void RenderBmMapOnBg2(void) {}
void MoveActiveUnit(int x, int y) { (void)x;(void)y; }
void RefreshEntityBmMaps(void) {}
void RenderBmMap(void) {}
void NewBMXFADE(s8 a) { (void)a; }
void EndAllMus(void) {}
void ShowUnitSprite(struct Unit * u) { (void)u; }
void RefreshUnitSprites(void) {}
struct Trap * GetTrapAt(int x, int y) { (void)x;(void)y; return NULL; }
void EquipUnitItemSlot(struct Unit * u, int s) { (void)u;(void)s; }
u32 ApplyUnitAction(ProcPtr p) { (void)p; return 0; }
bool UnitAddItem(struct Unit * u, int item) { (void)u;(void)item; return 0; }
void UnitRemoveItem(struct Unit * u, int s) { (void)u;(void)s; }
void NewPopup_ItemStealing(u16 item, ProcPtr p) { (void)item;(void)p; }
void ActionStaffDoorChestUseItem(ProcPtr p) { (void)p; }
void StartAvailableTileEvent(s8 x, s8 y) { (void)x;(void)y; }
void PlaySoundEffect(u16 id) { (void)id; }
ProcPtr NewPopup_Simple(const struct PopupInstruction * s, int d, int w, ProcPtr p) { (void)s;(void)d;(void)w;(void)p; return NULL; }
void StartCharacterEvent(u8 a, u8 b) { (void)a;(void)b; }
void RideBallista(struct Unit * u) { (void)u; }
void TryRemoveUnitFromBallista(struct Unit * u) { (void)u; }
void UpdateAllPhaseHealingAIStatus(void) {}
u16 gBG0TilemapBuffer[0x400];
u16 gBG1TilemapBuffer[0x400];
void BG_Fill(void * d, int v) { (void)d;(void)v; }
void BG_EnableSyncByMask(int m) { (void)m; }
s8 AiCanEquip(void) { return 0; }
s8 AiEquipGetFlags(u16 * f) { (void)f; return 0; }
void AiEquipGetDanger(int x, int y, u16 * a, u16 * b, u16 * c) { (void)x;(void)y;(void)a;(void)b;(void)c; }
void AiEquipBestConsideringDanger(u16 a, u16 b, u16 c, u16 * f) { (void)a;(void)b;(void)c;(void)f; }
s8 HandlePostActionTraps(ProcPtr p) { (void)p; return 0; }
s8 RunPotentialWaitEvents(void) { return 0; }

/* Simple deterministic unit loader matching FE8 UnitDefinition layout. */
static struct Unit * AllocUnitInFaction(u8 allegiance)
{
    int base = (allegiance == FACTION_ID_BLUE) ? FACTION_BLUE :
               (allegiance == FACTION_ID_GREEN) ? FACTION_GREEN : FACTION_RED;
    int maxN = (allegiance == FACTION_ID_BLUE) ? 62 :
               (allegiance == FACTION_ID_GREEN) ? 20 : 50;
    int i;
    for (i = 1; i <= maxN; i++)
    {
        struct Unit * u = GetUnit(base + i);
        if (u->pCharacterData == NULL)
        {
            memset(u, 0, sizeof(*u));
            u->index = (s8)(base + i);
            return u;
        }
    }
    return NULL;
}

int LoadUnits(const struct UnitDefinition * defs)
{
    int count = 0;
    for (; defs && defs->charIndex != 0; defs++)
    {
        int j;
        struct Unit * u = AllocUnitInFaction(defs->allegiance);
        EXPECT(u != NULL);
        u->pCharacterData = &sChars[defs->charIndex];
        u->pClassData = &sClasses[defs->classIndex];
        u->level = defs->level;
        u->xPos = defs->xPosition;
        u->yPos = defs->yPosition;
        u->maxHP = 25;
        u->curHP = 25;
        u->ai1 = defs->ai[0];
        u->ai2 = defs->ai[1];
        u->ai_config &= ~AI_UNIT_CONFIG_HEALTHRESHOLD_MASK;
        u->ai_config |= defs->ai[UDEF_AIIDX_AI_CONF_L];
        u->ai_config |= (u16)(defs->ai[UDEF_AIIDX_AI_CONF_H] << 8);
        for (j = 0; j < 4; j++)
            u->items[j] = defs->items[j];
        count++;
    }
    return count;
}

int Grado_LoadUnitsSafe(const struct UnitDefinition * defs)
{
    LoadUnits(defs);
    return 1;
}

static void RebuildUnitMap(void)
{
    int i;
    BmMapFill(gBmMapUnit, 0);
    for (i = 1; i < 0xC0; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u)) continue;
        if (u->state & (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED | US_BIT16)) continue;
        gBmMapUnit[u->yPos][u->xPos] = (u8)u->index;
    }
}

static void InitTablesAndMap(u8 chapter, int w, int h, const u8 * flatTerrain)
{
    int i, x, y;
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gAiState, 0, sizeof(gAiState));
    memset(&gAiDecision, 0, sizeof(gAiDecision));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));

    for (i = 0; i < 32; i++)
    {
        sTerrainRows[i] = sTerrainBuf[i];
        sUnitRows[i] = sUnitBuf[i];
        sMoveRows[i] = sMoveBuf[i];
        sRangeRows[i] = sRangeBuf[i];
        sOtherRows[i] = sOtherBuf[i];
        sFogRows[i] = sFogBuf[i];
        sHiddenRows[i] = sHiddenBuf[i];
    }
    memset(sHiddenBuf, 0, sizeof(sHiddenBuf));
    static const s8 sZeroTerrainBonus[65] = { 0 };
    for (i = 0; i < 256; i++)
    {
        sChars[i].number = (u8)i;
        sClasses[i].number = (u8)i;
        sClasses[i].baseMov = 5;
        sClasses[i].pMovCostTable[0] = TerrainTable_MovCost_CommonT1Normal;
        sClasses[i].pTerrainAvoidLookup = sZeroTerrainBonus;
        sClasses[i].pTerrainDefenseLookup = sZeroTerrainBonus;
        sClasses[i].pTerrainResistanceLookup = sZeroTerrainBonus;
    }
    InitProductionClassTables(sClasses);

    gPlaySt.chapterIndex = chapter;
    gPlaySt.faction = FACTION_GREEN;
    gBmMapSize.x = (s16)w;
    gBmMapSize.y = (s16)h;
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++)
            gBmMapTerrain[y][x] = flatTerrain[y * w + x];
}

static void StepGreenUnit(struct Unit * u)
{
    RebuildUnitMap();
    gActiveUnit = u;
    gActiveUnitId = (u8)u->index;
    memset(&gAiDecision, 0, sizeof(gAiDecision));
    gAiState.decideState = 0;
    AiDecideMain();
    EXPECT(gAiDecision.actionPerformed == 1);
    u->xPos = (s8)gAiDecision.xMove;
    u->yPos = (s8)gAiDecision.yMove;
    if (gAiDecision.actionId == AI_ACTION_ESCAPE)
    {
        sMuActive = 0;
        EXPECT(AiEscapeAction(NULL) == 1);
    }
    RebuildUnitMap();
}

static int GradoAi_HostAbs(int v) { return (v < 0) ? -v : v; }

static void TestCh11AutonomousEscortAndDangerAvoidance(void)
{
    struct Unit * w0;
    struct Unit * w1;
    struct Unit * krahl;
    struct Unit * raider;
    struct Unit * rev;
    struct Unit * amelia;
    u16 safe = 0;
    int turn;

    /* 1. Danger avoidance control: Krahl alive at (11,6) with Steel Axe + Longbow (range 2-3),
     *    Brigand cleared. Wagon 0 at (4,6) MUST advance east to (7,6) and MUST NOT enter
     *    Krahl's Longbow range at (8,6) or (9,6)! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    w0 = &gUnitArrayGreen[0];
    w1 = &gUnitArrayGreen[1];
    EXPECT(w0->pCharacterData->number == GRADO_CHAR_CH11_GRAIN_WAGON);
    EXPECT(w1->pCharacterData->number == GRADO_CHAR_CH11_GRAIN_WAGON);
    EXPECT(w0->ai1 == AI_A_06 && w0->ai2 == GRADO_AI_B_ESCORT_DEST);
    EXPECT(w1->ai1 == AI_A_06 && w1->ai2 == GRADO_AI_B_ESCORT_DEST);
    EXPECT(gGreenAiEscapePoints[GRADO_CHAPTER_CH11][0].x == 24
        && gGreenAiEscapePoints[GRADO_CHAPTER_CH11][0].y == 8
        && gGreenAiEscapePoints[GRADO_CHAPTER_CH11][0].facing == 5);

    raider = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
    rev = GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER);
    krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);
    EXPECT(raider != NULL && rev != NULL && krahl != NULL);
    raider->state |= US_DEAD;
    rev->state |= US_DEAD;

    StepGreenUnit(w0);
    /* Must advance east from (4,6) toward bridge (9,6) while strictly avoiding Krahl's
     * Longbow range 2-3 from (11,6): Manhattan distance to (11,6) MUST be > 3 and danger == 0! */
    EXPECT(w0->xPos >= 8 && gBmMapOther[w0->yPos][w0->xPos] == 0);
    EXPECT((GradoAi_HostAbs(w0->xPos - 14) + GradoAi_HostAbs(w0->yPos - 8)) > 3);
    EXPECT(gAiDecision.actionId == AI_ACTION_NONE);

    /* Next turn with Krahl STILL alive: Wagon 0 holds outside Krahl's Longbow range! */
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[w0->yPos][w0->xPos] == 0);
    EXPECT((GradoAi_HostAbs(w0->xPos - 14) + GradoAi_HostAbs(w0->yPos - 8)) > 3);

    /* 2. Now kill Krahl -> Wagon 0 immediately crosses bridge (12,8) and enters East Ration Depot (24,8) within 5 turns! */
    krahl->state |= US_DEAD;
    for (turn = 0; turn < 6 && UNIT_IS_VALID(w0); turn++)
        StepGreenUnit(w0);
    EXPECT(!UNIT_IS_VALID(w0)); /* escaped cleanly into depot (24,8) */
    EXPECT(gAiDecision.actionId == AI_ACTION_ESCAPE);
    EXPECT(gAiDecision.xMove == 24 && gAiDecision.yMove == 8 && gAiDecision.xTarget == 5);
    EXPECT(CheckFlag(EVFLAG_TMP(22)));
    EXPECT(!CheckFlag(EVFLAG_TMP(27))); /* independent EVT_LIST_CMD_E(27) ready to fire UI-NOTICE-CH11-GRAIN-DELIVERED */
    EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
    EXPECT(GradoCh11_IsConvoyLost() == FALSE);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH11_GRAIN_SAFE, GRADO_CHAPTER_CH11, &safe) == GRADO_STATE_VALUE_VALID && safe == 1);

    /* Wagon 1 ALSO marches all the way across bridge (9,6) into depot (18,6); even with 0 wagons
     * left on the map, GradoCh11_IsConvoyLost() MUST stay FALSE because grain is already delivered! */
    for (turn = 0; turn < 7 && UNIT_IS_VALID(w1); turn++)
        StepGreenUnit(w1);
    EXPECT(!UNIT_IS_VALID(w1));
    EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
    EXPECT(GradoCh11_IsConvoyLost() == FALSE);

    /* 3. Amelia-already-on-(18,6) control: Wagon at (14,6) enters depot from adjacent (17,6) without colliding! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 24;
    amelia->yPos = 8;
    w0 = &gUnitArrayGreen[0];
    w0->xPos = 20;
    w0->yPos = 8;
    StepGreenUnit(w0);
    EXPECT(!UNIT_IS_VALID(w0));
    EXPECT(gAiDecision.actionId == AI_ACTION_ESCAPE && gAiDecision.xMove == 23 && gAiDecision.yMove == 8);
    EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
    EXPECT(amelia->xPos == 24 && amelia->yPos == 8);

    /* 4. Pre-fix negative control: setting ai2 = AI_B_03 leaves the wagon completely frozen! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    w0 = &gUnitArrayGreen[0];
    w0->ai2 = AI_B_03;
    RebuildUnitMap();
    gActiveUnit = w0;
    gActiveUnitId = (u8)w0->index;
    memset(&gAiDecision, 0, sizeof(gAiDecision));
    EXPECT(AiTryExecScriptB() == 1);
    EXPECT(gAiDecision.actionPerformed == 0);
    EXPECT(w0->xPos == 4 && w0->yPos == 8);
}

static void TestCh15EnvoyAutonomousEscort(void)
{
    struct Unit * envoy;
    int i, turn;

    InitTablesAndMap(GRADO_CHAPTER_CH15, 24, 16, &sCh15Terrain[0][0]);
    GradoCh15_InitOpeningState();
    envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
    EXPECT(envoy != NULL && envoy->ai1 == AI_A_06 && envoy->ai2 == GRADO_AI_B_ESCORT_DEST);

    /* Clear enemies so Envoy routes through south entrance (15,11)->(15,10)->(14,6) in <=5 turns. */
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u))
            u->state |= US_DEAD;
    }

    for (turn = 0; turn < 9; turn++)
    {
        StepGreenUnit(envoy);
        EXPECT(UNIT_IS_VALID(envoy)); /* MUST NEVER disappear/escape! */
        EXPECT(gAiDecision.actionId == AI_ACTION_NONE);
        if (GradoCh15_IsEnvoyAtTemple())
            break;
    }
    EXPECT(GradoCh15_IsEnvoyAtTemple() == TRUE);
    EXPECT(GradoCh15_IsEnvoyAlive() == TRUE);
    EXPECT(!(envoy->xPos == 21 && envoy->yPos == 7)); /* throne (21,7) stays clear for Amelia! */

    /* If Envoy is placed directly onto throne (21,7), it steps off onto another temple tile! */
    envoy->xPos = 21;
    envoy->yPos = 7;
    StepGreenUnit(envoy);
    EXPECT(GradoCh15_IsEnvoyAtTemple() == TRUE);
    EXPECT(!(envoy->xPos == 21 && envoy->yPos == 7));
}

static void TestCh16EvacueesAutonomousEscape(void)
{
    int i;
    u16 evac = 0;

    InitTablesAndMap(GRADO_CHAPTER_CH16, 26, 18, &sCh16Terrain[0][0]);
    GradoCh16_InitOpeningState();
    EXPECT(gGreenAiEscapePoints[GRADO_CHAPTER_CH16][0].x == 1
        && gGreenAiEscapePoints[GRADO_CHAPTER_CH16][0].y == 6
        && gGreenAiEscapePoints[GRADO_CHAPTER_CH16][0].facing == FACING_LEFT);

    for (i = 0; i < 3; i++)
    {
        struct Unit * u = &gUnitArrayGreen[i];
        int t;
        EXPECT(UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH16_EVACUEE);
        EXPECT(u->ai1 == AI_A_06 && u->ai2 == GRADO_AI_B_ESCORT_DEST);
        for (t = 0; t < 3 && UNIT_IS_VALID(u); t++)
            StepGreenUnit(u);
        EXPECT(!UNIT_IS_VALID(u));
        EXPECT(gAiDecision.actionId == AI_ACTION_ESCAPE && gAiDecision.xMove == 1 && gAiDecision.xTarget == FACING_LEFT);
        EXPECT(CheckFlag(EVFLAG_TMP(24)));
        GradoCh16_CheckWestEscape();
        EXPECT(gEventSlots[EVT_SLOT_C] == 1);
        EXPECT(!CheckFlag(EVFLAG_TMP(24)));
    }
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH16_EVAC, GRADO_CHAPTER_CH16, &evac) == GRADO_STATE_VALUE_VALID && evac == 3);
    EXPECT(GradoCh16_CountEvacuated() == 3);
}

static void TestEscortReviewEdgeCases(void)
{
    struct Unit * w0;
    struct Unit * envoy;
    struct Unit * evac;
    struct Unit * foe;
    struct Unit * blocker;
    int i;

    /* 1. Damaged (<50% HP) escort NPCs MUST NOT be hijacked by DecideHealOrEscape (NoRecovery=0x04),
     *    and pre-fix ai_config=0 negative control MUST be hijacked to AI_ACTION_NONE on Fort (18,6)! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    w0 = &gUnitArrayGreen[0];
    EXPECT((w0->ai_config & AI_UNIT_CONFIG_HEALTHRESHOLD_MASK) == GRADO_AI_C_NO_RECOVERY);
    w0->xPos = 20;
    w0->yPos = 8;
    w0->curHP = 5; /* 20% HP (< 50% default enterThreshold) */
    sHealHijackCount = 0;
    StepGreenUnit(w0);
    EXPECT(sHealHijackCount == 0);
    EXPECT(!UNIT_IS_VALID(w0));
    EXPECT(gAiDecision.actionId == AI_ACTION_ESCAPE && gAiDecision.xMove == 24 && gAiDecision.yMove == 8);

    /* Negative control: pre-fix ai_config = 0 hijacks damaged wagon into AI_ACTION_NONE on Fort (24,8)! */
    w0 = &gUnitArrayGreen[1];
    w0->xPos = 20;
    w0->yPos = 8;
    w0->curHP = 5;
    w0->ai_config = 0;
    sHealHijackCount = 0;
    StepGreenUnit(w0);
    EXPECT(sHealHijackCount == 1);
    EXPECT(UNIT_IS_VALID(w0));
    EXPECT(gAiDecision.actionId == AI_ACTION_NONE && w0->xPos == 24 && w0->yPos == 8);

    /* Damaged CH-16 Evacuee (<50% HP) escapes west instead of chasing Weiss's Fort (17,6). */
    InitTablesAndMap(GRADO_CHAPTER_CH16, 26, 18, &sCh16Terrain[0][0]);
    GradoCh16_InitOpeningState();
    evac = &gUnitArrayGreen[0];
    EXPECT((evac->ai_config & AI_UNIT_CONFIG_HEALTHRESHOLD_MASK) == GRADO_AI_C_NO_RECOVERY);
    evac->xPos = 3;
    evac->curHP = 5;
    sHealHijackCount = 0;
    StepGreenUnit(evac);
    EXPECT(sHealHijackCount == 0);
    EXPECT(!UNIT_IS_VALID(evac) && gAiDecision.actionId == AI_ACTION_ESCAPE && gAiDecision.xMove == 1);

    /* 2A. Production TerrainTable_MovCost_BrigandNormal river-crossing threat on CH-11:
     *     CH-11 Brigand at (8,4) (production TerrainTable_MovCost_BrigandNormal, river cost 5) can
     *     ford TERRAIN_RIVER at (9,5) directly rather than detouring around the bridge, so (10,5) is
     *     threatened with danger >= 1; Wagon at (9,6) avoids any Brigand-threatened tile! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_AMELIA)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_NATASHA)->state |= US_DEAD;
    gUnitArrayGreen[1].state |= US_DEAD;
    foe = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
    EXPECT(foe->pClassData->pMovCostTable[0] == TerrainTable_MovCost_BrigandNormal);
    foe->xPos = 14;
    foe->yPos = 7; /* Plains east of river (13,7)/(12,7): MOV 5 crosses (13,7) river [cost 5] and hits (12,7)/(13,6)/(13,8)! */
    w0 = &gUnitArrayGreen[0];
    w0->xPos = 4;
    w0->yPos = 8;
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[7][13] >= 1 && gBmMapOther[6][13] >= 1 && gBmMapOther[7][12] >= 1);
    EXPECT(gBmMapOther[w0->yPos][w0->xPos] == 0);

    /* 2B. 1-tile corridor vacatable origin: Wagon on CH-11 bridge (9,6) with non-river-crossing
     *     mobile red Fighter at (11,6) (production TerrainTable_MovCost_FighterNormal, MOV 5, Steel Axe
     *     range 1; (10,6) & (8,6) are Forest cost 2, rivers impassable). Vacating (9,6) lets Fighter cross
     *     (11,6)->(10,6)[2]->(9,6)[3]->(8,6)[5] and hit (7,6)/(8,5)/(8,7); pre-fix blocked at (9,6) and left
     *     all west-bank tiles at danger == 0! Wagon MUST flee off the bridge to a genuinely safe tile! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_AMELIA)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_NATASHA)->state |= US_DEAD;
    gUnitArrayGreen[1].state |= US_DEAD;
    foe = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
    foe->pClassData = &sClasses[CLASS_FIGHTER];
    EXPECT(foe->pClassData->pMovCostTable[0] == TerrainTable_MovCost_FighterNormal);
    foe->xPos = 14;
    foe->yPos = 8;
    w0 = &gUnitArrayGreen[0];
    w0->xPos = 12;
    w0->yPos = 8;
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[8][11] >= 1 && gBmMapOther[8][10] >= 1 && gBmMapOther[7][11] >= 1 && gBmMapOther[9][11] >= 1);
    EXPECT(gBmMapOther[w0->yPos][w0->xPos] == 0);
    EXPECT(w0->xPos <= 10 && !(w0->xPos == 10 && w0->yPos == 8));

    /* 2C. Sequential two-wagon vacating corridor regression: Wagon 0 at (9,6) acts FIRST while
     *     un-acted Wagon 1 stands on (8,6) and mobile Fighter stands at (11,6). Because Wagon 1 will
     *     vacate (8,6) later in the same Green Phase, Wagon 0's danger map MUST clear (8,6) too so
     *     (7,6) is marked dangerous (gBmMapOther[6][7] >= 1), preventing Wagon 0 from stopping at (7,6)! */
    {
        struct Unit * w1;
        InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
        GradoCh11_InitOpeningState();
        GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
        GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
        GetUnitFromCharId(GRADO_CHAR_AMELIA)->state |= US_DEAD;
        GetUnitFromCharId(GRADO_CHAR_NATASHA)->state |= US_DEAD;
        foe = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
        foe->pClassData = &sClasses[CLASS_FIGHTER];
        foe->xPos = 14;
        foe->yPos = 8;
        w0 = &gUnitArrayGreen[0];
        w1 = &gUnitArrayGreen[1];
        w0->xPos = 12;
        w0->yPos = 8;
        w1->xPos = 11;
        w1->yPos = 8;
        w0->state &= ~(US_UNSELECTABLE | US_HAS_MOVED_AI);
        w1->state &= ~(US_UNSELECTABLE | US_HAS_MOVED_AI);

        StepGreenUnit(w0);
        w0->state |= (US_UNSELECTABLE | US_HAS_MOVED_AI);
        /* Wagon 1's occupancy at (11,8) was restored after danger flood AND (10,8) was marked dangerous! */
        EXPECT(gBmMapUnit[8][11] == (u8)w1->index);
        EXPECT(gBmMapOther[8][11] >= 1 && gBmMapOther[8][10] >= 1);
        EXPECT(gBmMapOther[w0->yPos][w0->xPos] == 0);
        EXPECT(!(w0->xPos == 10 && w0->yPos == 8));

        /* Now Wagon 1 acts sequentially in the same Green Phase and also retreats to safety! */
        StepGreenUnit(w1);
        w1->state |= (US_UNSELECTABLE | US_HAS_MOVED_AI);
        EXPECT(gBmMapOther[w1->yPos][w1->xPos] == 0);
        EXPECT(!(w1->xPos == 11 && w1->yPos == 8) && !(w1->xPos == 10 && w1->yPos == 8));
    }

    /* 3. Signed s8 Unit.index vs u8 occ: mobile red Archer (index=(s8)0x81 == -127, Steel Bow range 2)
     *    surrounded on all 4 orthogonal neighbors by allied red units so its ONLY valid tile is its own!
     *    Its range-2 tiles MUST still be marked dangerous and Wagon MUST avoid them. */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    gUnitArrayGreen[1].state |= US_DEAD;
    foe = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
    EXPECT((int)foe->index < 0 && (u8)foe->index == 0x81);
    foe->xPos = 7;
    foe->yPos = 6;
    foe->items[0] = ITEM_BOW_STEEL; /* range 2 only */
    foe->items[1] = 0;
    foe->ai2 = AI_B_00; /* mobile red unit! */
    /* Box foe in at (6,6), (8,6), (7,5), (7,7) with stationary unarmed red blockers so ONLY (7,6) is reachable! */
    {
        const s8 dirs[4][2] = { { -1, 0 }, { 1, 0 }, { 0, -1 }, { 0, 1 } };
        for (i = 0; i < 4; i++)
        {
            blocker = AllocUnitInFaction(FACTION_ID_RED);
            EXPECT(blocker != NULL);
            blocker->pCharacterData = &sChars[GRADO_CHAR_CH11_RAIDER];
            blocker->pClassData = &sClasses[CLASS_FIGHTER];
            blocker->maxHP = 20;
            blocker->curHP = 20;
            blocker->xPos = (s8)(7 + dirs[i][0]);
            blocker->yPos = (s8)(6 + dirs[i][1]);
            blocker->items[0] = 0; /* unarmed so ONLY foe contributes danger */
            blocker->ai1 = AI_A_03;
            blocker->ai2 = AI_B_03; /* stationary blocker cannot vacate */
        }
    }
    w0 = &gUnitArrayGreen[0];
    w0->xPos = 3;
    w0->yPos = 6;
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[6][5] >= 1 && gBmMapOther[5][6] >= 1 && gBmMapOther[7][6] >= 1);
    EXPECT(gBmMapOther[w0->yPos][w0->xPos] == 0);

    /* 3B. Mobile allied enemy blocker can vacate earlier in Enemy Phase: mobile Archer at (8,4)
     *     (MOV 5, Steel Bow range 2) with a mobile unarmed red ally at (3,4) (5 plains tiles west!).
     *     Once the mobile ally moves off (3,4), the Archer can step onto (3,4) and shoot (1,4);
     *     therefore (1,4) MUST have gBmMapOther[4][1] >= 1! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_AMELIA)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_NATASHA)->state |= US_DEAD;
    gUnitArrayGreen[1].state |= US_DEAD;
    foe = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
    foe->pClassData = &sClasses[CLASS_ARCHER]; /* MOV 5, CommonT1Normal */
    foe->xPos = 8;
    foe->yPos = 6;
    foe->items[0] = ITEM_BOW_STEEL; /* range 2 */
    foe->items[1] = 0;
    foe->ai2 = AI_B_00; /* mobile attacker */
    blocker = AllocUnitInFaction(FACTION_ID_RED);
    EXPECT(blocker != NULL);
    blocker->pCharacterData = &sChars[GRADO_CHAR_CH11_RAIDER];
    blocker->pClassData = &sClasses[CLASS_FIGHTER];
    blocker->maxHP = 20;
    blocker->curHP = 20;
    blocker->xPos = 3;
    blocker->yPos = 6; /* Plains, exact distance 5 west of Archer (8,6) */
    blocker->items[0] = 0; /* unarmed mobile red ally */
    blocker->ai1 = AI_A_00;
    blocker->ai2 = AI_B_00;
    w0 = &gUnitArrayGreen[0];
    w0->xPos = 1;
    w0->yPos = 10;
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[6][1] >= 1); /* (3,6) mobile-ally endpoint included -> (1,6) is in bow range! */

    /* 3C. Recovery-aware immobility (Copilot #5110584082) -- wounded attacker & wounded blocker:
     *     (a) Full-HP Krahl (AI_A_03, AI_B_03, ai_config=0) at (11,6) is immobile so (7,6) has danger==0;
     *         wounded Krahl (<50% HP) can move and attack via DecideHealOrEscape so (7,6) MUST have danger>=1;
     *         wounded Krahl with AI_UNIT_CONFIG_FLAG_STAY or GRADO_AI_C_NO_RECOVERY stays anchored (danger==0)!
     *     (b) Full-HP AI_A_03/AI_B_03 blocker at (3,4) permanently blocks Archer (8,4) so (1,4) has danger==0;
     *         wounded (<50% HP) AI_A_03/AI_B_03 blocker can vacate via DecideHealOrEscape so (1,4) has danger>=1! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    gUnitArrayGreen[1].state |= US_DEAD;
    foe = GetUnitFromCharId(GRADO_CHAR_KRAHL);
    w0 = &gUnitArrayGreen[0];
    foe->maxHP = 40;
    foe->curHP = 40;
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[8][10] == 0); /* Full-HP Krahl stays anchored at (14,8), Longbow max range 3 -> (11,8) */

    w0->xPos = 4;
    w0->yPos = 8;
    foe->curHP = 10; /* 25% HP < 50% enterThreshold -> can move via DecideHealOrEscape! */
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[8][10] >= 1); /* Wounded Krahl threatens (10,8) via movement + Longbow! */

    w0->xPos = 4;
    w0->yPos = 8;
    foe->ai_config = GRADO_AI_C_NO_RECOVERY; /* NoRecovery keeps wounded AI_B_03 Krahl strictly immobile */
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[8][10] == 0);

    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_AMELIA)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_NATASHA)->state |= US_DEAD;
    gUnitArrayGreen[1].state |= US_DEAD;
    foe = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
    foe->pClassData = &sClasses[CLASS_ARCHER];
    foe->xPos = 8;
    foe->yPos = 6;
    foe->items[0] = ITEM_BOW_STEEL; /* range 2 */
    foe->items[1] = 0;
    foe->ai2 = AI_B_00;
    blocker = AllocUnitInFaction(FACTION_ID_RED);
    EXPECT(blocker != NULL);
    blocker->pCharacterData = &sChars[GRADO_CHAR_CH11_RAIDER];
    blocker->pClassData = &sClasses[CLASS_FIGHTER];
    blocker->maxHP = 20;
    blocker->curHP = 20; /* Full HP -> strictly immobile AI_A_03/AI_B_03 blocker! */
    blocker->xPos = 3;
    blocker->yPos = 6;
    blocker->items[0] = 0;
    blocker->ai1 = AI_A_03;
    blocker->ai2 = AI_B_03;
    blocker->ai_config = 0;
    w0 = &gUnitArrayGreen[0];
    w0->xPos = 1;
    w0->yPos = 10;
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[6][1] == 0); /* Full-HP immobile blocker at (3,6) excludes (3,6) -> (1,6) safe! */

    blocker->curHP = 5; /* 25% HP < 50% -> wounded AI_B_03 blocker can vacate via DecideHealOrEscape! */
    w0->xPos = 1;
    w0->yPos = 10;
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[6][1] >= 1); /* Vacatable wounded blocker endpoint included -> (1,6) dangerous! */

    /* 4. CH-15 ARRIVE_STAY threatened-zone retreat: Envoy already inside temple zone at (14,4)
     *    while stationary Boss Holk at (15,5) (Silver Axe 1 + Steel Bow 2) threatens ALL 6 non-throne
     *    tiles of (14..16,4..6). Envoy MUST step out to a safe adjacent tile (danger == 0), NOT stay! */
    InitTablesAndMap(GRADO_CHAPTER_CH15, 24, 16, &sCh15Terrain[0][0]);
    GradoCh15_InitOpeningState();
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && u->pCharacterData->number != GRADO_CHAR_BOSS_CH15_HOLK)
            u->state |= US_DEAD;
    }
    envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
    EXPECT((envoy->ai_config & AI_UNIT_CONFIG_HEALTHRESHOLD_MASK) == GRADO_AI_C_NO_RECOVERY);
    envoy->xPos = 20;
    envoy->yPos = 6;
    envoy->curHP = 5; /* also exercises damaged Envoy via AiDecideMain! */
    sHealHijackCount = 0;
    StepGreenUnit(envoy);
    EXPECT(sHealHijackCount == 0);
    EXPECT(gBmMapOther[6][20] >= 1 && gBmMapOther[7][20] >= 1 && gBmMapOther[8][20] >= 1);
    EXPECT(gBmMapOther[envoy->yPos][envoy->xPos] == 0);
    EXPECT(!(envoy->xPos == 21 && envoy->yPos == 7));

    /* 5. CH-15 throne (15,5) strict exclusion in fallback loop: place stationary Longbow (range 2-3)
     *    Archers at (15,4) and (15,6). Throne (15,5) is at distance 1 from both (danger == 0), while
     *    EVERY reachable tile for Envoy at (14,5) with MOV 1 -- (14,5), (14,4), (14,6), (13,5) -- has
     *    danger >= 1! Pre-fix fallback stepped onto (15,5) because danger == 0; post-fix excludes (15,5)! */
    InitTablesAndMap(GRADO_CHAPTER_CH15, 24, 16, &sCh15Terrain[0][0]);
    GradoCh15_InitOpeningState();
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u))
            u->state |= US_DEAD;
    }
    {
        const s8 bowPos[2][2] = { { 21, 6 }, { 21, 8 } };
        for (i = 0; i < 2; i++)
        {
            foe = AllocUnitInFaction(FACTION_ID_RED);
            EXPECT(foe != NULL);
            foe->pCharacterData = &sChars[GRADO_CHAR_CH15_MILITIA];
            foe->pClassData = &sClasses[CLASS_ARCHER];
            foe->maxHP = 25;
            foe->curHP = 25;
            foe->xPos = bowPos[i][0];
            foe->yPos = bowPos[i][1];
            foe->items[0] = ITEM_BOW_LONGBOW; /* range 2-3 only */
            foe->ai1 = AI_A_03;
            foe->ai2 = AI_B_03; /* stationary */
        }
    }
    envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
    sClasses[CLASS_BISHOP].baseMov = 1; /* reachable: (14,5), (15,5), (14,4), (14,6), (13,5) */
    envoy->xPos = 20;
    envoy->yPos = 7;
    StepGreenUnit(envoy);
    EXPECT(gBmMapOther[7][21] == 0);
    EXPECT(gBmMapOther[7][20] >= 1 && gBmMapOther[6][20] >= 1 && gBmMapOther[8][20] >= 1 && gBmMapOther[7][19] >= 1);
    EXPECT(!(envoy->xPos == 21 && envoy->yPos == 7));
}

static void StepRedUnitThroughRealAi(struct Unit * u)
{
    gActiveUnit = u;
    gActiveUnitId = (u8)u->index;
    gAiState.flags = 0;
    gAiState.decideState = 0;
    memset(&gAiDecision, 0, sizeof(gAiDecision));
    RefreshEntityBmMaps();
    /* Mirror src/cp_decide.c::CpDecide_Main (AiUpdateNoMoveFlag -> AiDecideMain). */
    AiUpdateNoMoveFlag(gActiveUnit);
    for (int step = 0; step < 6 && !gAiDecision.actionPerformed; step++)
        AiDecideMain();
}

static void TestRangeGuardVsStationaryAi(void)
{
    struct Unit * amelia;
    struct Unit * foe;
    struct Unit * w0;

    /* Real compiled FE8 cp_script.c + cp_data.c (gAiScript_ActionInRange / gAiScript_ActionStanding /
     * AiScr_AiB_NeverMove) + cp_decide.c + bmidoten.c regression for #724:
     *   1. Range Guard { AI_A_00, AI_B_03 }:
     *      - Target outside mov + weapon range -> holds tile (actionPerformed == 0, AI_FLAG_STAY == 0).
     *      - Target inside mov + weapon range (NOT adjacent) -> moves onto reachable attack tile & attacks!
     *      - Escort danger map treats { AI_A_00, AI_B_03 } as mobile (gBmMapOther covers mov + weapon range).
     *   2. Stationary Guard { AI_A_03, AI_B_03 } (bosses, gate/door/ballista/NPC-protection guards):
     *      - Target inside mov + weapon range (NOT adjacent) -> sets AI_FLAG_STAY, NEVER moves or attacks!
     *      - Target in standing weapon range (adjacent) -> attacks WITHOUT leaving its tile!
     *      - Escort danger map treats { AI_A_03, AI_B_03 } as strictly immobile (standing weapon range only). */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 26, 17, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_NATASHA)->state |= US_DEAD;
    gUnitArrayGreen[1].state |= US_DEAD;

    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    foe = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
    w0 = &gUnitArrayGreen[0];
    w0->state |= US_DEAD;

    foe->pClassData = &sClasses[CLASS_FIGHTER]; /* MOV 5 */
    foe->xPos = 10;
    foe->yPos = 8;
    foe->items[0] = ITEM_AXE_STEEL; /* range 1 */
    foe->items[1] = 0;
    {
        struct UnitDefinition rgDef = { .ai = { AI_A_00, AI_B_03, 0, 0 } };
        foe->ai_config = 0;
        CharStoreAI(foe, &rgDef);
    }

    /* 1A. Range Guard { AI_A_00, AI_B_03 }: target at (2,8) -> dist 8 > mov 5 + range 1 -> holds tile!
     *     Negative control { AI_A_00, AI_B_00 } (Aggressive): advances toward (2,8) via AiScr_AiB_MoveToEnemy! */
    amelia->xPos = 2;
    amelia->yPos = 8;
    StepRedUnitThroughRealAi(foe);
    EXPECT((gAiState.flags & AI_FLAG_STAY) == 0);
    EXPECT(gAiDecision.actionPerformed == 0);

    foe->ai1 = AI_A_00;
    foe->ai2 = AI_B_00;
    StepRedUnitThroughRealAi(foe);
    EXPECT((gAiState.flags & AI_FLAG_STAY) == 0);
    EXPECT(gAiDecision.actionPerformed == 1);
    {
        int disp = abs(gAiDecision.xMove - foe->xPos) + abs(gAiDecision.yMove - foe->yPos);
        EXPECT(disp >= 1 && disp <= UNIT_MOV(foe));
        EXPECT(gBmMapMovement[gAiDecision.yMove][gAiDecision.xMove] <= UNIT_MOV(foe));
        EXPECT(gAiDecision.xMove < foe->xPos);
        EXPECT(abs(gAiDecision.xMove - amelia->xPos) + abs(gAiDecision.yMove - amelia->yPos)
               < abs(foe->xPos - amelia->xPos) + abs(foe->yPos - amelia->yPos));
    }
    foe->ai1 = AI_A_00;
    foe->ai2 = AI_B_03;

    /* 1B. Range Guard { AI_A_00, AI_B_03 }: target enters mov+range at (6,8) (dist 4 <= 6, NOT adjacent!)
     *     -> real gAiScript_ActionInRange moves foe to (7,8) and chooses AI_ACTION_COMBAT! */
    amelia->xPos = 6;
    amelia->yPos = 8;
    StepRedUnitThroughRealAi(foe);
    EXPECT((gAiState.flags & AI_FLAG_STAY) == 0);
    EXPECT(gAiDecision.actionPerformed == 1);
    EXPECT(gAiDecision.actionId == AI_ACTION_COMBAT);
    EXPECT(gAiDecision.unitId == (u8)foe->index);
    EXPECT(gAiDecision.targetId == (u8)amelia->index);
    EXPECT(abs(gAiDecision.xMove - amelia->xPos) + abs(gAiDecision.yMove - amelia->yPos) == 1);
    EXPECT(!(gAiDecision.xMove == foe->xPos && gAiDecision.yMove == foe->yPos));

    /* 2A. Stationary Guard { AI_A_03, AI_B_03 }: target at (6,8) (dist 4, inside mov+range, NOT adjacent)
     *     -> real gAiScript_ActionStanding sets AI_FLAG_STAY and NEVER moves or attacks! */
    foe->ai1 = AI_A_03;
    foe->ai2 = AI_B_03;
    StepRedUnitThroughRealAi(foe);
    EXPECT((gAiState.flags & AI_FLAG_STAY) != 0);
    EXPECT(gAiDecision.actionPerformed == 0);

    /* 2B. Stationary Guard { AI_A_03, AI_B_03 }: target steps adjacent at (9,8) (dist 1)
     *     -> attacks from (10,8) WITHOUT moving! */
    amelia->xPos = 9;
    amelia->yPos = 8;
    StepRedUnitThroughRealAi(foe);
    EXPECT((gAiState.flags & AI_FLAG_STAY) != 0);
    EXPECT(gAiDecision.actionPerformed == 1);
    EXPECT(gAiDecision.actionId == AI_ACTION_COMBAT);
    EXPECT(gAiDecision.xMove == 10 && gAiDecision.yMove == 8);

    /* 2C. Config-Stay Negative Control { AI_A_00, AI_B_03, 0, 0x20 }:
     *     real production CharStoreAI sets AI_UNIT_CONFIG_FLAG_STAY (1 << 13), so even with
     *     AI_A_00, AiUpdateNoMoveFlag locks movement for dist-4 target (6,8)! */
    {
        struct UnitDefinition stayDef = { .ai = { AI_A_00, AI_B_03, 0, 0x20 } };
        struct UnitDefinition cleanRg = { .ai = { AI_A_00, AI_B_03, 0, 0 } };
        foe->ai_config = 0;
        CharStoreAI(foe, &stayDef);
        EXPECT((foe->ai_config & AI_UNIT_CONFIG_FLAG_STAY) != 0);
        amelia->xPos = 6;
        amelia->yPos = 8;
        StepRedUnitThroughRealAi(foe);
        EXPECT((gAiState.flags & AI_FLAG_STAY) != 0);
        EXPECT(gAiDecision.actionPerformed == 0);
        /* Reset via CharStoreAI to clean { AI_A_00, AI_B_03, 0, 0 } for danger-map check below. */
        foe->ai_config = 0;
        CharStoreAI(foe, &cleanRg);
    }

    /* 3. Escort danger map agreement (providers/cp_script.c::GradoAi_IsEnemyStrictlyImmobile):
     *    { AI_A_00, AI_B_03, 0, 0 } projects mov+range onto (6,8), while { AI_A_03, AI_B_03, 0, 0 }
     *    and { AI_A_00, AI_B_03, 0, 0x20 } leave (6,8) safe! */
    amelia->state |= US_DEAD;
    w0->state &= ~US_DEAD;
    w0->xPos = 2;
    w0->yPos = 8;
    {
        struct UnitDefinition cleanRg = { .ai = { AI_A_00, AI_B_03, 0, 0 } };
        foe->ai_config = 0;
        CharStoreAI(foe, &cleanRg);
    }
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[8][6] >= 1);

    w0->xPos = 2;
    w0->yPos = 8;
    {
        struct UnitDefinition statDef = { .ai = { AI_A_03, AI_B_03, 0, 0 } };
        foe->ai_config = 0;
        CharStoreAI(foe, &statDef);
    }
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[8][6] == 0 && gBmMapOther[8][9] >= 1);

    w0->xPos = 2;
    w0->yPos = 8;
    {
        struct UnitDefinition stayDef = { .ai = { AI_A_00, AI_B_03, 0, 0x20 } };
        foe->ai_config = 0;
        CharStoreAI(foe, &stayDef);
    }
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[8][6] == 0 && gBmMapOther[8][9] >= 1);
}

int main(void)
{
    TestCh11AutonomousEscortAndDangerAvoidance();
    TestCh15EnvoyAutonomousEscort();
    TestCh16EvacueesAutonomousEscape();
    TestEscortReviewEdgeCases();
    TestRangeGuardVsStationaryAi();
    printf("{\"status\":\"ok\",\"tests\":[\"CH11-ESCORT-SAFE\",\"CH15-ENVOY-ESCORT\",\"CH16-EVAC-ESCAPE\",\"ESCORT-REVIEW-EDGE-CASES\",\"RANGE-GUARD-VS-STATIONARY-AI\"]}\n");
    return 0;
}
"""


class GradoEscortAndSubsidyTests(unittest.TestCase):
    def test_real_escort_ai_on_committed_ch11_ch15_ch16_maps(self) -> None:
        cc = shutil.which("gcc") or shutil.which("cc")
        self.assertIsNotNone(cc, "host C compiler required")
        game = load_game_data(ROOT)
        tid = _load_terrain_ids()

        with tempfile.TemporaryDirectory(prefix="grado-escort-ai-") as td_str:
            td = Path(td_str)
            gen_inc = td / "gen_text/include"
            (gen_inc / "constants").mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/texttools/textprocess.py"),
                    str(GRADO / "text/release_texts.txt"),
                    str(GRADO / "text/textdefs.txt"),
                    str(td / "gen_text/msg_data.c"),
                    str(gen_inc / "constants/msg.h"),
                    "utf8",
                    "--grammar",
                    "native",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )

            gen_data = td / "gen_data"
            gen_data.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.generated_data",
                    "generate",
                    "--table",
                    "movecost",
                    "--source",
                    str(ROOT / "src/data/movecost.json"),
                    "--out-dir",
                    str(gen_data),
                    "--inventory",
                    str(gen_data / "movecost_inventory.md"),
                    "--no-roundtrip",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )

            classes_data = json.loads((ROOT / "src/data/classes.json").read_text(encoding="utf-8"))
            class_init_lines = [
                "static void InitProductionClassTables(struct ClassData * classes) {"
            ]
            for entry in classes_data["classes"]:
                cls_sym = entry.get("class")
                mov = entry.get("base", {}).get("mov")
                tbls = entry.get("movCostTable") or []
                if cls_sym and mov is not None and tbls and tbls[0]:
                    class_init_lines.append(
                        f"    classes[{cls_sym}].baseMov = {int(mov)};"
                        f" classes[{cls_sym}].pMovCostTable[0] = {tbls[0]};"
                    )
            class_init_lines.append("}\n")

            maps_h = td / "grado_test_maps.h"
            maps_h.write_text(
                "\n".join(class_init_lines)
                + _format_c_terrain_array("sCh11Terrain", game.chapters_by_key["CH11"].terrain_grid, tid)
                + _format_c_terrain_array("sCh15Terrain", game.chapters_by_key["CH15"].terrain_grid, tid)
                + _format_c_terrain_array("sCh16Terrain", game.chapters_by_key["CH16"].terrain_grid, tid),
                encoding="ascii",
            )

            harness_c = td / "test_escort_ai.c"
            harness_c.write_text(HOST_HARNESS_C, encoding="utf-8")

            def _patch_provider(src_rel: str, inc_rel: str, out_name: str) -> Path:
                src = (ROOT / src_rel).read_text(encoding="utf-8")
                patched = (
                    src.replace(
                        '#include "global.h"',
                        '#include "global.h"\n#undef CONST_DATA\n#define CONST_DATA',
                        1,
                    )
                    .replace(f'#include "../../../{inc_rel}"', f'#include "{ROOT / inc_rel}"')
                    .replace('#include "../include/', f'#include "{GRADO / "include"}/')
                )
                out = td / out_name
                out.write_text(patched, encoding="utf-8")
                return out

            cp_script_host = _patch_provider(
                "examples/restoration-of-grado/providers/cp_script.c",
                "src/cp_script.c",
                "cp_script_host.c",
            )
            cp_perform_host = _patch_provider(
                "examples/restoration-of-grado/providers/cp_perform.c",
                "src/cp_perform.c",
                "cp_perform_host.c",
            )
            cp_data_host = _patch_provider(
                "examples/restoration-of-grado/providers/cp_data.c",
                "src/cp_data.c",
                "cp_data_host.c",
            )
            cp_decide_host = td / "cp_decide_host.c"
            cp_decide_host.write_text(
                (ROOT / "src/cp_decide.c")
                .read_text(encoding="utf-8")
                .replace(
                    '#include "global.h"',
                    '#include "global.h"\n#undef CONST_DATA\n#define CONST_DATA\n#undef EWRAM_DATA\n#define EWRAM_DATA',
                    1,
                ),
                encoding="utf-8",
            )

            common = [
                cc,
                "-std=gnu11",
                "-fgnu89-inline",
                "-Wall",
                "-Wextra",
                "-Werror=implicit-function-declaration",
                "-Wno-unused-parameter",
                "-Wno-unused-variable",
                "-Wno-unused-function",
                "-Wno-int-to-pointer-cast",
                "-Wno-pointer-to-int-cast",
                "-Wno-address-of-packed-member",
                "-Wno-sign-compare",
                "-Wno-missing-field-initializers",
                "-Wno-type-limits",
                "-Wno-override-init",
                "-no-pie",
                "-funsigned-char",
                "-ffunction-sections",
                "-fdata-sections",
                "-DMODERN=1",
                "-DNONMATCHING=1",
                "-DBUGFIX=1",
                "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0",
                "-DFE8_EXPANSION_AUTOPLAY_ENABLED=0",
                "-DFE8_EXPANSION_SAVE_COMPAT_EPOCH=256",
                "-I",
                str(td),
                "-I",
                str(gen_inc),
                "-include",
                str(gen_inc / "constants/msg.h"),
                "-I",
                str(ROOT / "include"),
                "-I",
                str(ROOT),
            ]

            sources = [
                harness_c,
                cp_script_host,
                cp_perform_host,
                cp_data_host,
                cp_decide_host,
                ROOT / "src/cp_battle.c",
                ROOT / "src/cp_utility.c",
                ROOT / "src/cpextra_80407F0.c",
                ROOT / "src/bmidoten.c",
                gen_data / "data_movecost.c",
                GRADO / "src/ch11_events.c",
                GRADO / "src/ch15_events.c",
                GRADO / "src/ch16_events.c",
                GRADO / "src/state.c",
                GRADO / "src/values.c",
                GRADO / "src/campaign_state.c",
            ]
            objs: list[Path] = []
            for idx, src in enumerate(sources):
                obj = td / f"obj_{idx}_{src.stem}.o"
                res = subprocess.run(
                    common + ["-c", str(src), "-o", str(obj)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    res.returncode,
                    0,
                    f"Compile failed for {src}:\n{res.stdout}\n{res.stderr}",
                )
                objs.append(obj)

            exe = td / "test_escort_ai"
            link = subprocess.run(
                common + [str(o) for o in objs] + ["-Wl,--gc-sections", "-o", str(exe)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(link.returncode, 0, f"Link failed:\n{link.stdout}\n{link.stderr}")

            run = subprocess.run([str(exe)], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(run.returncode, 0, f"Run failed:\n{run.stdout}\n{run.stderr}")
            payload = json.loads(run.stdout.strip().splitlines()[-1])
            self.assertEqual(payload["status"], "ok")
            self.assertEqual(
                payload["tests"],
                [
                    "CH11-ESCORT-SAFE",
                    "CH15-ENVOY-ESCORT",
                    "CH16-EVAC-ESCAPE",
                    "ESCORT-REVIEW-EDGE-CASES",
                    "RANGE-GUARD-VS-STATIONARY-AI",
                ],
            )

    def test_opening_subsidies_have_guarded_narrative_text_before_gold_popup(self) -> None:
        cc = shutil.which("gcc") or shutil.which("cc")
        self.assertIsNotNone(cc)
        with tempfile.TemporaryDirectory(prefix="grado-subsidy-bc-") as td_str:
            td = Path(td_str)
            gen_inc = td / "gen_text/include"
            (gen_inc / "constants").mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/texttools/textprocess.py"),
                    str(GRADO / "text/release_texts.txt"),
                    str(GRADO / "text/textdefs.txt"),
                    str(td / "gen_text/msg_data.c"),
                    str(gen_inc / "constants/msg.h"),
                    "utf8",
                    "--grammar",
                    "native",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )
            msg_h = (gen_inc / "constants/msg.h").read_text(encoding="utf-8")
            msg_ids = {
                m.group(1): int(m.group(2), 0)
                for m in re.finditer(r"#define\s+(GRADO_MSG_[A-Z0-9_]+)\s+(0x[0-9A-Fa-f]+|\d+)", msg_h)
            }

            def _preprocess(path: Path) -> str:
                return subprocess.check_output(
                    [
                        cc,
                        "-E",
                        "-P",
                        "-DMODERN=1",
                        "-DNONMATCHING=1",
                        "-I",
                        str(gen_inc),
                        "-include",
                        str(gen_inc / "constants/msg.h"),
                        "-I",
                        str(ROOT / "include"),
                        "-I",
                        str(ROOT),
                        str(path),
                    ],
                    cwd=ROOT,
                    text=True,
                )

            # Execute real compiled EventScr control flow (ASMC -> BEQ -> LABEL -> TEXTSHOW -> SVAL -> GIVEITEMTOMAIN)
            # for both claim_ret == 1 (first claim / state met) and claim_ret == 0 (Prep reload / state unmet)!
            def _eval_opening_guard(
                c_text: str,
                arr_name: str,
                claim_fn: str,
                expected_msg_macro: str,
                tag: str,
            ) -> dict[str, int]:
                tmp_src = td / f"check_{arr_name}_{tag}.c"
                patched = c_text.replace(
                    f"static CONST_DATA EventScr {arr_name}[]",
                    f"const EventScr {arr_name}[]",
                )
                tmp_src.write_text(
                    patched.replace('#include "../include/', f'#include "{GRADO / "include"}/'),
                    encoding="utf-8",
                )
                pp = _preprocess(tmp_src)
                m = re.search(rf"\b{re.escape(arr_name)}\s*\[\s*\]\s*=\s*\{{(.*?)\}};", pp, re.S)
                self.assertIsNotNone(m)
                body = m.group(1)
                # Tag the exact claim ASMC with sentinel 0x5CA10001UL; zero all other symbol addresses.
                tagged_body = re.sub(rf"\b{re.escape(claim_fn)}\b", "0x5CA10001UL", body)
                int_body = re.sub(r"\b(?:Grado[A-Za-z0-9_]*|EventScr_[A-Za-z0-9_]*|sGrado[A-Za-z0-9_]*)\b", "0", tagged_body)
                eval_c = td / f"eval_{arr_name}_{tag}.c"
                eval_c.write_text(
                    '#include <stdio.h>\n'
                    '#include <string.h>\n'
                    '#include "global.h"\n'
                    '#include "event.h"\n'
                    '#include "eventscript.h"\n'
                    '#include "EAstdlib.h"\n'
                    '#include "constants/characters.h"\n'
                    '#include "constants/backgrounds.h"\n'
                    '#include "constants/event-flags.h"\n'
                    '#include "constants/msg.h"\n'
                    '#include "constants/songs.h"\n'
                    '#include "examples/restoration-of-grado/include/grado_roster.h"\n'
                    '#include "examples/restoration-of-grado/include/grado_visuals.h"\n'
                    f'static const EventScr kArr[] = {{ {int_body} }};\n'
                    'struct RunOut { int claim_hits, text_hits, give_hits, text_ord, give_ord; unsigned long give_gold; };\n'
                    'static struct RunOut RunScript(const EventScr * arr, size_t n, unsigned long claimRet) {\n'
                    '    struct RunOut r;\n'
                    '    unsigned long slots[EVENT_SLOT_COUNT];\n'
                    '    size_t pc = 0;\n'
                    '    int seq = 0, guard = 0;\n'
                    '    memset(&r, 0, sizeof(r));\n'
                    '    memset(slots, 0, sizeof(slots));\n'
                    '    while (pc < n && ++guard < 4096) {\n'
                    '        unsigned long w = (unsigned long)arr[pc];\n'
                    '        unsigned int cmd = (w >> 8) & 0xFFu;\n'
                    '        unsigned int len = (w >> 4) & 0x0Fu;\n'
                    '        unsigned int sub = w & 0x0Fu;\n'
                    '        unsigned int arg0 = (w >> 16) & 0xFFFFu;\n'
                    '        size_t step = (len >= 2u) ? (len / 2u) : 1u;\n'
                    '        if (cmd == EV_CMD_END) break;\n'
                    '        if (cmd == EV_CMD_SVAL && arg0 < EVENT_SLOT_COUNT && pc + 1 < n) {\n'
                    '            slots[arg0] = (unsigned long)arr[pc + 1];\n'
                    '        } else if (cmd == EV_CMD_ASMC && pc + 1 < n) {\n'
                    '            if ((unsigned long)arr[pc + 1] == 0x5CA10001UL) {\n'
                    '                r.claim_hits++;\n'
                    '                slots[EVT_SLOT_C] = claimRet;\n'
                    '            } else {\n'
                    '                slots[EVT_SLOT_C] = 1UL;\n'
                    '            }\n'
                    '        } else if (cmd == EV_CMD_CHECKSTATE || cmd == EV_CMD_EVCHECK) {\n'
                    '            slots[EVT_SLOT_C] = 1UL;\n'
                    '        } else if (cmd == EV_CMD_BRANCH && sub == EVSUBCMD_BEQ && pc + 1 < n) {\n'
                    '            unsigned long p1 = (unsigned long)arr[pc + 1];\n'
                    '            unsigned int s1 = p1 & 0xFFFFu;\n'
                    '            unsigned int s2 = (p1 >> 16) & 0xFFFFu;\n'
                    '            if (s1 < EVENT_SLOT_COUNT && s2 < EVENT_SLOT_COUNT && slots[s1] == slots[s2]) {\n'
                    '                size_t scan = 0;\n'
                    '                while (scan < n) {\n'
                    '                    unsigned long sw = (unsigned long)arr[scan];\n'
                    '                    unsigned int scmd = (sw >> 8) & 0xFFu;\n'
                    '                    unsigned int slen = (sw >> 4) & 0x0Fu;\n'
                    '                    unsigned int sarg = (sw >> 16) & 0xFFFFu;\n'
                    '                    size_t sstep = (slen >= 2u) ? (slen / 2u) : 1u;\n'
                    '                    if (scmd == EV_CMD_LABEL && sarg == arg0) { pc = scan + sstep; goto jumped; }\n'
                    '                    scan += sstep;\n'
                    '                }\n'
                    '            }\n'
                    '        } else if (cmd == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW) {\n'
                    f'            if (arg0 == (unsigned int){expected_msg_macro}) {{\n'
                    '                r.text_hits++;\n'
                    '                if (r.text_ord == 0) r.text_ord = ++seq;\n'
                    '            }\n'
                    '        } else if (cmd == EV_CMD_GIVEITEM && sub == EVSUBCMD_GIVEITEMTOMAIN) {\n'
                    '            r.give_hits++;\n'
                    '            if (r.give_ord == 0) r.give_ord = ++seq;\n'
                    '            r.give_gold = slots[EVT_SLOT_3];\n'
                    '        }\n'
                    '        pc += step;\n'
                    '    jumped:;\n'
                    '    }\n'
                    '    return r;\n'
                    '}\n'
                    'int main(void) {\n'
                    '    size_t n = sizeof(kArr) / sizeof(kArr[0]);\n'
                    '    EventScr mutHoist[512];\n'
                    '    EventScr mutStrip[512];\n'
                    '    size_t pc = 0, beqPos = (size_t)-1, beqLen = 0, txtPos = (size_t)-1, txtLen = 0;\n'
                    '    int seenClaim = 0;\n'
                    '    struct RunOut r1 = RunScript(kArr, n, 1UL);\n'
                    '    struct RunOut r0 = RunScript(kArr, n, 0UL);\n'
                    '    struct RunOut rHoist0, rStrip1;\n'
                    '    if (n > 512) return 2;\n'
                    '    memcpy(mutHoist, kArr, n * sizeof(EventScr));\n'
                    '    memcpy(mutStrip, kArr, n * sizeof(EventScr));\n'
                    '    while (pc < n) {\n'
                    '        unsigned long w = (unsigned long)kArr[pc];\n'
                    '        unsigned int cmd = (w >> 8) & 0xFFu;\n'
                    '        unsigned int len = (w >> 4) & 0x0Fu;\n'
                    '        unsigned int sub = w & 0x0Fu;\n'
                    '        unsigned int arg0 = (w >> 16) & 0xFFFFu;\n'
                    '        size_t step = (len >= 2u) ? (len / 2u) : 1u;\n'
                    '        if (cmd == EV_CMD_ASMC && pc + 1 < n && (unsigned long)kArr[pc + 1] == 0x5CA10001UL) seenClaim = 1;\n'
                    '        else if (seenClaim && beqPos == (size_t)-1 && cmd == EV_CMD_BRANCH && sub == EVSUBCMD_BEQ) { beqPos = pc; beqLen = step; }\n'
                    f'        else if (seenClaim && txtPos == (size_t)-1 && cmd == EV_CMD_DISPLAYTEXT && sub == EVSUBCMD_TEXTSHOW && arg0 == (unsigned int){expected_msg_macro}) {{ txtPos = pc; txtLen = step; }}\n'
                    '        pc += step;\n'
                    '    }\n'
                    '    if (beqPos == (size_t)-1 || txtPos == (size_t)-1 || txtPos < beqPos + beqLen) return 3;\n'
                    '    /* Out-of-guard mutation on decoded EventScr words: hoist TEXTSHOW ahead of BEQ. */\n'
                    '    memmove(&mutHoist[beqPos + txtLen], &mutHoist[beqPos], (txtPos - beqPos) * sizeof(EventScr));\n'
                    '    memcpy(&mutHoist[beqPos], &kArr[txtPos], txtLen * sizeof(EventScr));\n'
                    '    /* Stripped-dialogue mutation on decoded EventScr words: replace TEXTSHOW with EV_CMD_NOP. */\n'
                    '    mutStrip[txtPos] = (EventScr)((EV_CMD_NOP << 8) | ((txtLen * 2u) << 4));\n'
                    '    rHoist0 = RunScript(mutHoist, n, 0UL);\n'
                    '    rStrip1 = RunScript(mutStrip, n, 1UL);\n'
                    '    printf("{\\"c1\\":%d,\\"t1\\":%d,\\"g1\\":%d,\\"to1\\":%d,\\"go1\\":%d,\\"gold1\\":%lu,'
                    '\\"c0\\":%d,\\"t0\\":%d,\\"g0\\":%d,\\"hoist_t0\\":%d,\\"strip_t1\\":%d}\\n",\n'
                    '           r1.claim_hits, r1.text_hits, r1.give_hits, r1.text_ord, r1.give_ord, r1.give_gold,\n'
                    '           r0.claim_hits, r0.text_hits, r0.give_hits, rHoist0.text_hits, rStrip1.text_hits);\n'
                    '    return 0;\n'
                    '}\n',
                    encoding="utf-8",
                )
                eval_exe = td / f"eval_{arr_name}_{tag}"
                ev_res = subprocess.run(
                    [cc, "-std=gnu11", "-DMODERN=1", "-DNONMATCHING=1", "-I", str(gen_inc), "-include", str(gen_inc / "constants/msg.h"), "-I", str(ROOT / "include"), "-I", str(ROOT), str(eval_c), "-o", str(eval_exe)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(ev_res.returncode, 0, f"eval compile failed:\n{ev_res.stdout}\n{ev_res.stderr}")
                return json.loads(subprocess.check_output([str(eval_exe)], text=True).strip())

            def _assert_guarded_subsidy(
                c_text: str,
                arr_name: str,
                claim_fn: str,
                expected_msg_macro: str,
                expected_gold: int,
                tag: str,
            ) -> None:
                res = _eval_opening_guard(c_text, arr_name, claim_fn, expected_msg_macro, tag)
                # Claim returns 1: dialogue executes strictly before GIVEITEMTOMAIN with exact gold in SLOT_3.
                self.assertEqual(res["c1"], 1, f"{arr_name}: claim ASMC not executed")
                self.assertEqual(res["t1"], 1, f"{arr_name}: expected guarded TEXTSHOW when claim==1")
                self.assertEqual(res["g1"], 1, f"{arr_name}: expected GIVEITEMTOMAIN when claim==1")
                self.assertGreater(res["go1"], res["to1"], f"{arr_name}: GIVEITEMTOMAIN must follow TEXTSHOW")
                self.assertEqual(res["gold1"], expected_gold, f"{arr_name}: SLOT_3 gold mismatch")
                # Claim returns 0 (e.g. CH-02 Prep reload, CH-11 STATE-RENAIS!=FULL, CH-16 STATE-WYVERN!=SHIELD):
                # NEITHER TEXTSHOW nor GIVEITEMTOMAIN may execute!
                self.assertEqual(res["c0"], 1, f"{arr_name}: claim ASMC not executed on 0-path")
                self.assertEqual(res["t0"], 0, f"{arr_name}: TEXTSHOW leaked when claim==0 (outside BEQ guard!)")
                self.assertEqual(res["g0"], 0, f"{arr_name}: GIVEITEMTOMAIN leaked when claim==0")
                # Decoded-bytecode negative controls (formatting/whitespace independent!):
                # (a) hoisting TEXTSHOW ahead of BEQ exposes leaked dialogue on claim==0
                self.assertEqual(res["hoist_t0"], 1, f"{arr_name}: decoded out-of-guard mutation must expose leaked TEXTSHOW on claim==0")
                # (b) replacing TEXTSHOW with NOP exposes missing dialogue on claim==1
                self.assertEqual(res["strip_t1"], 0, f"{arr_name}: decoded stripped-dialogue mutation must record 0 TEXTSHOW hits on claim==1")

            ch02_src = (GRADO / "src/ch02_events.c").read_text(encoding="utf-8")
            ch11_src = (GRADO / "src/ch11_events.c").read_text(encoding="utf-8")
            ch16_src = (GRADO / "src/ch16_events.c").read_text(encoding="utf-8")

            _assert_guarded_subsidy(ch02_src, "EventScr_GradoCh02_Opening", "GradoCh02_ClaimOpeningStipend", "GRADO_MSG_SCN_CH02_OPEN_STIPEND", 1500, "pos")
            _assert_guarded_subsidy(ch11_src, "EventScr_GradoCh11_Opening", "GradoCh11_ClaimPostPrepSubsidy", "GRADO_MSG_SCN_CH11_RENAIS_SUBSIDY", 1000, "pos")
            _assert_guarded_subsidy(ch16_src, "EventScr_GradoCh16_Opening", "GradoCh16_ClaimOpeningBonus", "GRADO_MSG_SCN_CH16_WYVERN_BONUS", 500, "pos")

    def test_tc_grado_enemy_ai_range_001_all_22_chapters_range_guard_vs_stationary_audit(self) -> None:
        """TC-GRADO-ENEMY-AI-RANGE-001 (#724): verify all 11 safe field range-guards use
        {AI_A_00, AI_B_03} while the complete 60-entry set of bosses, gate/door/dais/altar/
        depot/ballista/Shadowshot/wavering/NPC-protection guards across all 22 chapters and
        difficulty variants strictly preserves {AI_A_03, AI_B_03}."""
        game = load_game_data(ROOT)
        expected_range_guards = {
            ("CH00", "sGradoCh00EnemyUnitsNormal", "GRADO_CHAR_CH00_FLAG_RAIDER", "CLASS_ARCHER", 13, 7),
            ("CH00", "sGradoCh00EnemyUnitsEasy", "GRADO_CHAR_CH00_FLAG_RAIDER", "CLASS_ARCHER", 13, 7),
            ("CH01", "sGradoCh01EnemiesNormal", "GRADO_CHAR_CH01_BRIGAND", "CLASS_BRIGAND", 14, 5),
            ("CH01", "sGradoCh01EnemiesEasy", "GRADO_CHAR_CH01_BRIGAND", "CLASS_BRIGAND", 14, 5),
            ("CH03", "sGradoCh03HoldoutsNormal", "GRADO_CHAR_CH03_CAMP_ARCHER", "CLASS_ARCHER", 4, 4),
            ("CH03", "sGradoCh03HoldoutsNormal", "GRADO_CHAR_CH03_CAMP_ARCHER", "CLASS_ARCHER", 11, 4),
            ("CH03", "sGradoCh03HoldoutsEasy", "GRADO_CHAR_CH03_CAMP_ARCHER", "CLASS_ARCHER", 11, 4),
            ("CH05", "sGradoCh05EnemiesNormal", "GRADO_CHAR_CH05_ARSONIST", "CLASS_ARCHER", 12, 4),
            ("CH08", "sGradoCh08Enemies", "GRADO_CHAR_CH08_SALT_REBEL", "CLASS_FIGHTER", 8, 6),
            ("CH08", "sGradoCh08Enemies", "GRADO_CHAR_CH08_SALT_REBEL", "CLASS_ARCHER", 17, 6),
            ("CH14", "sGradoCh14Enemies", "GRADO_CHAR_CH14_RESTORATIONIST", "CLASS_SWORDMASTER", 19, 3),
        }
        expected_stationary_guards = {
            ("CH00", "sGradoCh00EnemyUnitsNormal", "GRADO_CHAR_BOSS_CH00_RAIDER", "CLASS_FIGHTER", 14, 5),
            ("CH00", "sGradoCh00EnemyUnitsEasy", "GRADO_CHAR_BOSS_CH00_RAIDER", "CLASS_FIGHTER", 14, 5),
            ("CH01", "sGradoCh01EnemiesNormal", "GRADO_CHAR_BOSS_CH01_GARR", "CLASS_BRIGAND", 15, 4),
            ("CH01", "sGradoCh01EnemiesEasy", "GRADO_CHAR_BOSS_CH01_GARR", "CLASS_BRIGAND", 15, 4),
            ("CH02", "sGradoCh02RoderichGroup", "GRADO_CHAR_RODERICH", "CLASS_GENERAL", 13, 2),
            ("CH02", "sGradoCh02RoderichGroup", "GRADO_CHAR_CH02_RODERICH_GUARD", "CLASS_ARMOR_KNIGHT", 12, 2),
            ("CH02", "sGradoCh02RoderichGroup", "GRADO_CHAR_CH02_RODERICH_GUARD", "CLASS_MYRMIDON", 14, 2),
            ("CH02", "sGradoCh02WaveringUnits", "GRADO_CHAR_CH02_WAVERING_GARRISON", "CLASS_SOLDIER", 9, 4),
            ("CH02", "sGradoCh02WaveringUnits", "GRADO_CHAR_CH02_WAVERING_GARRISON", "CLASS_CAVALIER", 9, 2),
            ("CH02", "sGradoCh02EnemyUnitsNormal", "GRADO_CHAR_CH02_OATHSWORN", "CLASS_FIGHTER", 13, 3),
            ("CH02", "sGradoCh02EnemyUnitsNormal", "GRADO_CHAR_CH02_OATHSWORN", "CLASS_ARCHER", 5, 6),
            ("CH02", "sGradoCh02EnemyUnitsNormal", "GRADO_CHAR_BOSS_CH02_DRUS", "CLASS_ARMOR_KNIGHT", 14, 1),
            ("CH02", "sGradoCh02EnemyUnitsEasy", "GRADO_CHAR_CH02_OATHSWORN", "CLASS_ARCHER", 5, 6),
            ("CH02", "sGradoCh02EnemyUnitsEasy", "GRADO_CHAR_BOSS_CH02_DRUS", "CLASS_ARMOR_KNIGHT", 14, 1),
            ("CH03", "sGradoCh03WaveringGroup", "GRADO_CHAR_CH03_WAVERING_WYVERN", "CLASS_WYVERN_RIDER", 5, 4),
            ("CH03", "sGradoCh03WaveringGroup", "GRADO_CHAR_CH03_WAVERING_WYVERN", "CLASS_WYVERN_RIDER", 12, 4),
            ("CH03", "sGradoCh03WaveringGroup", "GRADO_CHAR_NPC_CH03_KAHN", "CLASS_WYVERN_RIDER", 3, 2),
            ("CH03", "sGradoCh03HoldoutsNormal", "GRADO_CHAR_BALDRIC", "CLASS_WYVERN_RIDER", 8, 1),
            ("CH03", "sGradoCh03HoldoutsEasy", "GRADO_CHAR_BALDRIC", "CLASS_WYVERN_RIDER", 8, 1),
            ("CH04", "sGradoCh04EnemiesNormal", "GRADO_CHAR_CH04_GUARD_TROOP", "CLASS_FIGHTER", 8, 2),
            ("CH04", "sGradoCh04EnemiesNormal", "GRADO_CHAR_CH04_GUARD_TROOP", "CLASS_MERCENARY", 10, 2),
            ("CH04", "sGradoCh04EnemiesNormal", "GRADO_CHAR_CH04_GUARD_TROOP", "CLASS_SOLDIER", 8, 1),
            ("CH04", "sGradoCh04EnemiesNormal", "GRADO_CHAR_CH04_GUARD_TROOP", "CLASS_ARCHER", 10, 1),
            ("CH04", "sGradoCh04EnemiesNormal", "GRADO_CHAR_BOSS_CH04_HAGEN", "CLASS_FIGHTER", 9, 1),
            ("CH04", "sGradoCh04EnemiesEasy", "GRADO_CHAR_CH04_GUARD_TROOP", "CLASS_FIGHTER", 8, 2),
            ("CH04", "sGradoCh04EnemiesEasy", "GRADO_CHAR_CH04_GUARD_TROOP", "CLASS_MERCENARY", 10, 2),
            ("CH04", "sGradoCh04EnemiesEasy", "GRADO_CHAR_CH04_GUARD_TROOP", "CLASS_SOLDIER", 8, 1),
            ("CH04", "sGradoCh04EnemiesEasy", "GRADO_CHAR_CH04_GUARD_TROOP", "CLASS_ARCHER", 10, 1),
            ("CH04", "sGradoCh04EnemiesEasy", "GRADO_CHAR_BOSS_CH04_HAGEN", "CLASS_FIGHTER", 9, 1),
            ("CH05", "sGradoCh05EnemiesNormal", "GRADO_CHAR_CH05_ARSONIST", "CLASS_SOLDIER", 4, 4),
            ("CH05", "sGradoCh05EnemiesNormal", "GRADO_CHAR_BOSS_CH05_CORBIN", "CLASS_MERCENARY", 14, 5),
            ("CH05X", "sGradoCh05xEnemies", "GRADO_CHAR_BOSS_CH05X_ECHO", "CLASS_SHAMAN", 10, 2),
            ("CH06", "sGradoCh06Enemies", "GRADO_CHAR_BOSS_CH06_SELAS", "CLASS_ARCHER", 20, 8),
            ("CH07", "sGradoCh07Enemies", "GRADO_CHAR_BOSS_CH07_DELVIN", "CLASS_WYVERN_RIDER", 10, 3),
            ("CH07", "sGradoCh07Enemies", "GRADO_CHAR_NPC_CH07_ORAN", "CLASS_WYVERN_RIDER", 8, 10),
            ("CH07", "sGradoCh07Enemies", "GRADO_CHAR_CH07_WAVERING_GUARD", "CLASS_WYVERN_RIDER", 7, 9),
            ("CH07", "sGradoCh07Enemies", "GRADO_CHAR_CH07_WAVERING_GUARD", "CLASS_WYVERN_RIDER", 9, 9),
            ("CH07", "sGradoCh07Enemies", "GRADO_CHAR_CH07_HARDLINE_WYVERN", "CLASS_ARCHER", 7, 2),
            ("CH07", "sGradoCh07Enemies", "GRADO_CHAR_CH07_HARDLINE_WYVERN", "CLASS_ARCHER", 13, 2),
            ("CH07", "sGradoCh07Enemies", "GRADO_CHAR_BALDRIC", "CLASS_WYVERN_RIDER", 10, 1),
            ("CH08", "sGradoCh08Enemies", "GRADO_CHAR_CH08_SALT_REBEL", "CLASS_BRIGAND", 12, 12),
            ("CH08", "sGradoCh08Enemies", "GRADO_CHAR_KRAHL", "CLASS_WARRIOR", 15, 6),
            ("CH09", "sGradoCh09Enemies", "GRADO_CHAR_CH09_RIOTER", "CLASS_FIGHTER", 11, 2),
            ("CH09", "sGradoCh09Enemies", "GRADO_CHAR_BOSS_CH09_AGITATOR", "CLASS_MERCENARY", 17, 3),
            ("CH10", "sGradoCh10Enemies", "GRADO_CHAR_WEISS", "CLASS_DRUID", 10, 13),
            ("CH11", "sGradoCh11Enemies", "GRADO_CHAR_KRAHL", "CLASS_WARRIOR", 14, 8),
            ("CH12", "sGradoCh12Enemies", "GRADO_CHAR_BOSS_NEWLYON", "CLASS_NECROMANCER", 12, 2),
            ("CH13", "sGradoCh13Enemies", "GRADO_CHAR_CH13_WYVERN_OLD", "CLASS_WYVERN_RIDER", 11, 3),
            ("CH13", "sGradoCh13Enemies", "GRADO_CHAR_CH13_WYVERN_OLD", "CLASS_WYVERN_RIDER", 13, 3),
            ("CH13", "sGradoCh13Enemies", "GRADO_CHAR_BALDRIC", "CLASS_WYVERN_LORD", 20, 2),
            ("CH14", "sGradoCh14Enemies", "GRADO_CHAR_BOSS_CH14_VOSK", "CLASS_PALADIN", 22, 2),
            ("CH15", "sGradoCh15Enemies", "GRADO_CHAR_BOSS_CH15_HOLK", "CLASS_WARRIOR", 21, 7),
            ("CH16", "sGradoCh16Enemies", "GRADO_CHAR_WEISS", "CLASS_DRUID", 23, 8),
            ("CH16", "sGradoCh16RetainedDataExtra", "GRADO_CHAR_CH16_FISSURE_FOE", "CLASS_GORGON", 22, 10),
            ("CH17", "sGradoCh17Enemies", "GRADO_CHAR_PHANTOM_GLEN", "CLASS_WYVERN_LORD", 13, 4),
            ("CH17", "sGradoCh17Enemies", "GRADO_CHAR_RODERICH", "CLASS_GENERAL", 12, 3),
            ("CH18", "sGradoCh18Enemies", "GRADO_CHAR_LUND", "CLASS_SAGE", 21, 15),
            ("CH18X", "sGradoCh18xEnemies", "GRADO_CHAR_CH18X_ECHO", "CLASS_PHANTOM", 12, 2),
            ("CHFINAL", "sGradoChFinalEnemies", "GRADO_CHAR_BOSS_DREAM", "CLASS_NECROMANCER", 14, 2),
            ("CHFINAL", "sGradoChFinalWitnessWave", "GRADO_CHAR_CHFINAL_ECHO_FOE", "CLASS_GORGON", 4, 2),
        }

        def _parse_ai_cfg_byte(tok: str) -> int:
            return int(tok.strip(), 0)

        def _audit_guard_ai(records: list[tuple[tuple[str, str, str, str, int, int], list[str]]]) -> list[str]:
            errs: list[str] = []
            actual_rg: set[tuple[str, str, str, str, int, int]] = set()
            actual_st: set[tuple[str, str, str, str, int, int]] = set()
            for entry, ai in records:
                ai2 = tuple(ai[:2])
                ai_cfg_l = _parse_ai_cfg_byte(ai[2]) if len(ai) >= 3 else 0
                ai_cfg_h = _parse_ai_cfg_byte(ai[3]) if len(ai) >= 4 else 0
                if ai2 == ("AI_A_00", "AI_B_03"):
                    if len(ai) != 4 or ai_cfg_l != 0 or ai_cfg_h != 0:
                        errs.append(f"range-guard {entry} has non-zero AI config bytes {ai}")
                    else:
                        actual_rg.add(entry)
                elif ai2 == ("AI_A_03", "AI_B_03"):
                    if len(ai) != 4 or ai_cfg_l != 0 or ai_cfg_h != 0:
                        errs.append(f"stationary-guard {entry} has non-zero AI config bytes {ai}")
                    else:
                        actual_st.add(entry)
            if actual_rg != expected_range_guards:
                errs.append(f"range-guard mismatch: extra={actual_rg - expected_range_guards}, missing={expected_range_guards - actual_rg}")
            if actual_st != expected_stationary_guards:
                errs.append(f"stationary-guard mismatch: extra={actual_st - expected_stationary_guards}, missing={expected_stationary_guards - actual_st}")
            return errs

        live_records: list[tuple[tuple[str, str, str, str, int, int], list[str]]] = []
        for ch in game.chapters:
            for arr_name, units in ch.unit_arrays.items():
                for u in units:
                    if u.allegiance != "FACTION_ID_RED":
                        continue
                    live_records.append(((ch.key, arr_name, u.char_index, u.class_index, u.x, u.y), list(u.ai)))

        self.assertEqual(_audit_guard_ai(live_records), [])
        self.assertEqual(len(expected_range_guards), 11)
        self.assertEqual(len(expected_stationary_guards), 60)

        # Negative control: setting ai[3] = 0x20 (AI_UNIT_CONFIG_FLAG_STAY) on a registered range-guard
        # must fail the audit closed!
        sample_rg = next(e for e in sorted(expected_range_guards) if e[0] == "CH01")
        mutated_stay = [
            (entry, [ai[0], ai[1], ai[2], "0x20"] if entry == sample_rg else ai)
            for entry, ai in live_records
        ]
        stay_errs = _audit_guard_ai(mutated_stay)
        self.assertTrue(
            any("non-zero AI config bytes" in e and "CH01" in e for e in stay_errs),
            f"Expected AI_UNIT_CONFIG_FLAG_STAY mutation to fail closed, got {stay_errs}",
        )


if __name__ == "__main__":
    unittest.main()
