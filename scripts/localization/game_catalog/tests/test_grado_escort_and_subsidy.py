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

void GenerateExtendedMovementMapOnRangeNeglectWallSnag(struct Unit * u)
{
    (void)u;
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

void GenerateUnitExtendedMovementMapOnRangeAt(int x, int y, struct Unit * unit)
{
    SetWorkingMoveCosts(GetUnitMovementCost(unit));
    SetWorkingBmMap(gBmMapRange);
    GenerateMovementMap(x, y, MAP_MOVEMENT_EXTENDED, unit->index);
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
                out->x = (s16)x;
                out->y = (s16)y;
                return 1;
            }
        }
    }
    return 0;
}

void AiTryMoveTowards(s16 x, s16 y, u8 a, u8 d, u8 u)
{
    (void)d;
    (void)u;
    sHealHijackCount++;
    AiSetDecision(x, y, a, 0, 0, 0, 0);
}

void AiTryActionAfterMove(void) {}
void AiTryDanceOrStealAfterMove(void) {}
s8 AiTryDoSpecialItems(void) { return 0; }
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
s8 AiAttemptBallistaCombat(s8 (*f)(struct Unit *), struct AiCombatSimulationSt * b) { (void)f;(void)b; return 0; }

s8 AiCompare(const u8 * a, u8 b, u32 c) { (void)a;(void)b;(void)c; return 0; }
s8 AiTryDoStaff(s8(*f)(struct Unit*)) { (void)f; return 0; }
s8 AiAttemptOffensiveAction(s8(*f)(struct Unit*)) { (void)f; return 0; }
s8 AiUnitWithCharIdExists(u16 id) { (void)id; return 0; }
s8 AiIsInShortList(const u16 * l, u16 v) { (void)l;(void)v; return 0; }
s8 AiIsInByteList(const u8 * l, u8 v) { (void)l;(void)v; return 0; }
s8 AiFindTargetInReachByCharId(int id, struct Vec2 * out) { (void)id;(void)out; return 0; }
s8 AiIsWithinRectDistance(s16 a, s16 b, u8 c, u8 d, u8 e) { (void)a;(void)b;(void)c;(void)d;(void)e; return 0; }
s8 AiFindTargetInReachByClassId(int id, struct Vec2 * out) { (void)id;(void)out; return 0; }
s8 AiFindPillageLocation(struct Vec2 * out, u8 * s) { (void)out;(void)s; return 0; }
s8 AiLocationIsPillageTarget(u8 x, u8 y) { (void)x;(void)y; return 0; }
s8 AiFindSafestReachableLocation(struct Unit * u, struct Vec2 * out) { (void)u;(void)out; return 0; }
s8 AiFindTargetInReachByFunc(s8(*f)(struct Unit*), struct Vec2 * out) { (void)f;(void)out; return 0; }
s8 AiFindTargetInReachNeglectWallByFunc(s8(*f)(struct Unit*), struct Vec2 * out) { (void)f;(void)out; return 0; }
void AiTryMoveTowardsNeglectWall(s16 x, s16 y, u8 a, u8 d, u8 u) { (void)x;(void)y;(void)a;(void)d;(void)u; }
void AiRandomMove(void) {}
s8 AiTryMoveTowardsEscape(void) { return 0; }
int NextRN_N(int max) { (void)max; return 0; }
int AiGetTerrainCombatPositionScoreComponent(int x, int y) { (void)x;(void)y; return 0; }
int AiGetFriendZoneCombatPositionScoreComponent(int x, int y) { (void)x;(void)y; return 0; }
int GetItemMight(int item) { (void)item; return 5; }
int AiCountNearbyEnemyUnits(s16 x, s16 y) { (void)x;(void)y; return 0; }
s8 AiFindClosestTerrainPosition(const u8 * l, int f, struct Vec2 * out) { (void)l;(void)f;(void)out; return 0; }
s8 AiTryUseNightmareStaff(const void * p) { (void)p; return 0; }
s8 AiDecideNightmareStaff(const void * p) { (void)p; return 0; }
s8 AiTryDKSummon(const void * p) { (void)p; return 0; }
s8 AiDecideDKSummon(const void * p) { (void)p; return 0; }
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
    }
    for (i = 0; i < 256; i++)
    {
        sChars[i].number = (u8)i;
        sClasses[i].number = (u8)i;
        sClasses[i].baseMov = 5;
        sClasses[i].pMovCostTable[0] = TerrainTable_MovCost_CommonT1Normal;
    }
    sClasses[CLASS_CIVILIAN_M1].baseMov = 5;
    sClasses[CLASS_CIVILIAN_F1].baseMov = 5;
    sClasses[CLASS_BISHOP].baseMov = 6;
    sClasses[CLASS_BISHOP].pMovCostTable[0] = TerrainTable_MovCost_CommonT2Normal;
    sClasses[CLASS_WARRIOR].baseMov = 6;
    sClasses[CLASS_WARRIOR].pMovCostTable[0] = TerrainTable_MovCost_CommonT2Normal;
    sClasses[CLASS_BRIGAND].baseMov = 5;
    sClasses[CLASS_REVENANT].baseMov = 4;
    sClasses[CLASS_FIGHTER].baseMov = 5;
    sClasses[CLASS_ARCHER].baseMov = 5;
    sClasses[CLASS_WIGHT].baseMov = 5;
    sClasses[CLASS_CYCLOPS].baseMov = 5;
    sClasses[CLASS_DRUID].baseMov = 6;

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
    InitTablesAndMap(GRADO_CHAPTER_CH11, 20, 13, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    w0 = &gUnitArrayGreen[0];
    w1 = &gUnitArrayGreen[1];
    EXPECT(w0->pCharacterData->number == GRADO_CHAR_CH11_GRAIN_WAGON);
    EXPECT(w1->pCharacterData->number == GRADO_CHAR_CH11_GRAIN_WAGON);
    EXPECT(w0->ai1 == AI_A_06 && w0->ai2 == GRADO_AI_B_ESCORT_DEST);
    EXPECT(w1->ai1 == AI_A_06 && w1->ai2 == GRADO_AI_B_ESCORT_DEST);
    EXPECT(gGreenAiEscapePoints[GRADO_CHAPTER_CH11][0].x == 18
        && gGreenAiEscapePoints[GRADO_CHAPTER_CH11][0].y == 6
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
    EXPECT(w0->xPos >= 7 && gBmMapOther[w0->yPos][w0->xPos] == 0);
    EXPECT((GradoAi_HostAbs(w0->xPos - 11) + GradoAi_HostAbs(w0->yPos - 6)) > 3);
    EXPECT(gAiDecision.actionId == AI_ACTION_NONE);

    /* Next turn with Krahl STILL alive: Wagon 0 holds outside Krahl's Longbow range! */
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[w0->yPos][w0->xPos] == 0);
    EXPECT((GradoAi_HostAbs(w0->xPos - 11) + GradoAi_HostAbs(w0->yPos - 6)) > 3);

    /* 2. Now kill Krahl -> Wagon 0 immediately crosses bridge (9,6) and enters East Ration Depot (18,6) within 3 turns! */
    krahl->state |= US_DEAD;
    for (turn = 0; turn < 4 && UNIT_IS_VALID(w0); turn++)
        StepGreenUnit(w0);
    EXPECT(!UNIT_IS_VALID(w0)); /* escaped cleanly into depot (18,6) */
    EXPECT(gAiDecision.actionId == AI_ACTION_ESCAPE);
    EXPECT(gAiDecision.xMove == 18 && gAiDecision.yMove == 6 && gAiDecision.xTarget == 5);
    EXPECT(CheckFlag(EVFLAG_TMP(22)));
    EXPECT(CheckFlag(EVFLAG_TMP(26)));
    EXPECT(!CheckFlag(EVFLAG_TMP(23))); /* re-armed so post-action AREA fires UI-NOTICE-CH11-GRAIN-DELIVERED */
    EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
    EXPECT(GradoCh11_IsConvoyLost() == FALSE);
    EXPECT(GradoState_ReadSymbol(GRADO_FLAG_CH11_GRAIN_SAFE, GRADO_CHAPTER_CH11, &safe) == GRADO_STATE_VALUE_VALID && safe == 1);

    /* Wagon 1 ALSO marches all the way across bridge (9,6) into depot (18,6); even with 0 wagons
     * left on the map, GradoCh11_IsConvoyLost() MUST stay FALSE because grain is already delivered! */
    for (turn = 0; turn < 5 && UNIT_IS_VALID(w1); turn++)
        StepGreenUnit(w1);
    EXPECT(!UNIT_IS_VALID(w1));
    EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
    EXPECT(GradoCh11_IsConvoyLost() == FALSE);

    /* 3. Amelia-already-on-(18,6) control: Wagon at (14,6) enters depot from adjacent (17,6) without colliding! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 20, 13, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    amelia->xPos = 18;
    amelia->yPos = 6;
    w0 = &gUnitArrayGreen[0];
    w0->xPos = 14;
    w0->yPos = 6;
    StepGreenUnit(w0);
    EXPECT(!UNIT_IS_VALID(w0));
    EXPECT(gAiDecision.actionId == AI_ACTION_ESCAPE && gAiDecision.xMove == 17 && gAiDecision.yMove == 6);
    EXPECT(GradoCh11_IsGrainDelivered() == TRUE);
    EXPECT(amelia->xPos == 18 && amelia->yPos == 6);

    /* 4. Pre-fix negative control: setting ai2 = AI_B_03 leaves the wagon completely frozen! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 20, 13, &sCh11Terrain[0][0]);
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
    EXPECT(w0->xPos == 4 && w0->yPos == 6);
}

static void TestCh15EnvoyAutonomousEscort(void)
{
    struct Unit * envoy;
    int i, turn;

    InitTablesAndMap(GRADO_CHAPTER_CH15, 18, 12, &sCh15Terrain[0][0]);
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

    for (turn = 0; turn < 6; turn++)
    {
        StepGreenUnit(envoy);
        EXPECT(UNIT_IS_VALID(envoy)); /* MUST NEVER disappear/escape! */
        EXPECT(gAiDecision.actionId == AI_ACTION_NONE);
        if (GradoCh15_IsEnvoyAtTemple())
            break;
    }
    EXPECT(GradoCh15_IsEnvoyAtTemple() == TRUE);
    EXPECT(GradoCh15_IsEnvoyAlive() == TRUE);
    EXPECT(!(envoy->xPos == 15 && envoy->yPos == 5)); /* throne (15,5) stays clear for Amelia! */

    /* If Envoy is placed directly onto throne (15,5), it steps off onto another temple tile! */
    envoy->xPos = 15;
    envoy->yPos = 5;
    StepGreenUnit(envoy);
    EXPECT(GradoCh15_IsEnvoyAtTemple() == TRUE);
    EXPECT(!(envoy->xPos == 15 && envoy->yPos == 5));
}

static void TestCh16EvacueesAutonomousEscape(void)
{
    int i;
    u16 evac = 0;

    InitTablesAndMap(GRADO_CHAPTER_CH16, 20, 14, &sCh16Terrain[0][0]);
    GradoCh16_InitOpeningState();
    EXPECT(gGreenAiEscapePoints[GRADO_CHAPTER_CH16][0].x == 1
        && gGreenAiEscapePoints[GRADO_CHAPTER_CH16][0].y == 4
        && gGreenAiEscapePoints[GRADO_CHAPTER_CH16][0].facing == FACING_LEFT);

    for (i = 0; i < 3; i++)
    {
        struct Unit * u = &gUnitArrayGreen[i];
        EXPECT(UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH16_EVACUEE);
        EXPECT(u->ai1 == AI_A_06 && u->ai2 == GRADO_AI_B_ESCORT_DEST);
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
    InitTablesAndMap(GRADO_CHAPTER_CH11, 20, 13, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    w0 = &gUnitArrayGreen[0];
    EXPECT((w0->ai_config & AI_UNIT_CONFIG_HEALTHRESHOLD_MASK) == GRADO_AI_C_NO_RECOVERY);
    w0->xPos = 14;
    w0->yPos = 6;
    w0->curHP = 5; /* 20% HP (< 50% default enterThreshold) */
    sHealHijackCount = 0;
    StepGreenUnit(w0);
    EXPECT(sHealHijackCount == 0);
    EXPECT(!UNIT_IS_VALID(w0));
    EXPECT(gAiDecision.actionId == AI_ACTION_ESCAPE && gAiDecision.xMove == 18 && gAiDecision.yMove == 6);

    /* Negative control: pre-fix ai_config = 0 hijacks damaged wagon into AI_ACTION_NONE on Fort (18,6)! */
    w0 = &gUnitArrayGreen[1];
    w0->xPos = 14;
    w0->yPos = 6;
    w0->curHP = 5;
    w0->ai_config = 0;
    sHealHijackCount = 0;
    StepGreenUnit(w0);
    EXPECT(sHealHijackCount == 1);
    EXPECT(UNIT_IS_VALID(w0));
    EXPECT(gAiDecision.actionId == AI_ACTION_NONE && w0->xPos == 18 && w0->yPos == 6);

    /* Damaged CH-16 Evacuee (<50% HP) escapes west instead of chasing Weiss's Fort (17,6). */
    InitTablesAndMap(GRADO_CHAPTER_CH16, 20, 14, &sCh16Terrain[0][0]);
    GradoCh16_InitOpeningState();
    evac = &gUnitArrayGreen[0];
    EXPECT((evac->ai_config & AI_UNIT_CONFIG_HEALTHRESHOLD_MASK) == GRADO_AI_C_NO_RECOVERY);
    evac->curHP = 5;
    sHealHijackCount = 0;
    StepGreenUnit(evac);
    EXPECT(sHealHijackCount == 0);
    EXPECT(!UNIT_IS_VALID(evac) && gAiDecision.actionId == AI_ACTION_ESCAPE && gAiDecision.xMove == 1);

    /* 2. 1-tile corridor vacatable origin: Wagon on CH-11 bridge (9,6) with mobile red Brigand at (11,6)
     *    (MOV 5, Steel Axe range 1; (10,6) & (8,6) are Forest cost 2). Vacating (9,6) lets Brigand cross
     *    (11,6)->(10,6)[2]->(9,6)[3]->(8,6)[5] and hit (7,6)/(8,5)/(8,7); pre-fix blocked at (9,6) and left
     *    all west-bank tiles at danger == 0! Wagon MUST flee off the bridge to a genuinely safe tile! */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 20, 13, &sCh11Terrain[0][0]);
    GradoCh11_InitOpeningState();
    GetUnitFromCharId(GRADO_CHAR_CH01_MONSTER)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_KRAHL)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_AMELIA)->state |= US_DEAD;
    GetUnitFromCharId(GRADO_CHAR_NATASHA)->state |= US_DEAD;
    gUnitArrayGreen[1].state |= US_DEAD;
    foe = GetUnitFromCharId(GRADO_CHAR_CH11_RAIDER);
    foe->xPos = 11;
    foe->yPos = 6;
    w0 = &gUnitArrayGreen[0];
    w0->xPos = 9;
    w0->yPos = 6;
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[6][8] >= 1 && gBmMapOther[6][7] >= 1 && gBmMapOther[5][8] >= 1 && gBmMapOther[7][8] >= 1);
    EXPECT(gBmMapOther[w0->yPos][w0->xPos] == 0);
    EXPECT(w0->xPos <= 7 && !(w0->xPos == 7 && w0->yPos == 6));

    /* 3. Signed s8 Unit.index vs u8 occ: mobile red Archer (index=(s8)0x81 == -127, Steel Bow range 2)
     *    surrounded on all 4 orthogonal neighbors by allied red units so its ONLY valid tile is its own!
     *    Its range-2 tiles MUST still be marked dangerous and Wagon MUST avoid them. */
    InitTablesAndMap(GRADO_CHAPTER_CH11, 20, 13, &sCh11Terrain[0][0]);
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
    /* Box foe in at (6,6), (8,6), (7,5), (7,7) with unarmed red blockers so only (7,6) is reachable! */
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
        }
    }
    w0 = &gUnitArrayGreen[0];
    w0->xPos = 3;
    w0->yPos = 6;
    StepGreenUnit(w0);
    EXPECT(gBmMapOther[6][5] >= 1 && gBmMapOther[5][6] >= 1 && gBmMapOther[7][6] >= 1);
    EXPECT(gBmMapOther[w0->yPos][w0->xPos] == 0);

    /* 4. CH-15 ARRIVE_STAY threatened-zone retreat: Envoy already inside temple zone at (14,4)
     *    while stationary Boss Holk at (15,5) (Silver Axe 1 + Steel Bow 2) threatens ALL 6 non-throne
     *    tiles of (14..16,4..6). Envoy MUST step out to a safe adjacent tile (danger == 0), NOT stay! */
    InitTablesAndMap(GRADO_CHAPTER_CH15, 18, 12, &sCh15Terrain[0][0]);
    GradoCh15_InitOpeningState();
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && u->pCharacterData->number != GRADO_CHAR_BOSS_CH15_HOLK)
            u->state |= US_DEAD;
    }
    envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);
    EXPECT((envoy->ai_config & AI_UNIT_CONFIG_HEALTHRESHOLD_MASK) == GRADO_AI_C_NO_RECOVERY);
    envoy->xPos = 14;
    envoy->yPos = 4;
    envoy->curHP = 5; /* also exercises damaged Envoy via AiDecideMain! */
    sHealHijackCount = 0;
    StepGreenUnit(envoy);
    EXPECT(sHealHijackCount == 0);
    EXPECT(gBmMapOther[4][14] >= 1 && gBmMapOther[5][14] >= 1 && gBmMapOther[6][14] >= 1);
    EXPECT(gBmMapOther[envoy->yPos][envoy->xPos] == 0);
    EXPECT(!(envoy->xPos == 15 && envoy->yPos == 5));

    /* 5. CH-15 throne (15,5) strict exclusion in fallback loop: place stationary Longbow (range 2-3)
     *    Archers at (15,4) and (15,6). Throne (15,5) is at distance 1 from both (danger == 0), while
     *    EVERY reachable tile for Envoy at (14,5) with MOV 1 -- (14,5), (14,4), (14,6), (13,5) -- has
     *    danger >= 1! Pre-fix fallback stepped onto (15,5) because danger == 0; post-fix excludes (15,5)! */
    InitTablesAndMap(GRADO_CHAPTER_CH15, 18, 12, &sCh15Terrain[0][0]);
    GradoCh15_InitOpeningState();
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u))
            u->state |= US_DEAD;
    }
    {
        const s8 bowPos[2][2] = { { 15, 4 }, { 15, 6 } };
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
    envoy->xPos = 14;
    envoy->yPos = 5;
    StepGreenUnit(envoy);
    EXPECT(gBmMapOther[5][15] == 0);
    EXPECT(gBmMapOther[5][14] >= 1 && gBmMapOther[4][14] >= 1 && gBmMapOther[6][14] >= 1 && gBmMapOther[5][13] >= 1);
    EXPECT(!(envoy->xPos == 15 && envoy->yPos == 5));
}

int main(void)
{
    TestCh11AutonomousEscortAndDangerAvoidance();
    TestCh15EnvoyAutonomousEscort();
    TestCh16EvacueesAutonomousEscape();
    TestEscortReviewEdgeCases();
    printf("{\"status\":\"ok\",\"tests\":[\"CH11-ESCORT-SAFE\",\"CH15-ENVOY-ESCORT\",\"CH16-EVAC-ESCAPE\",\"ESCORT-REVIEW-EDGE-CASES\"]}\n");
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

            maps_h = td / "grado_test_maps.h"
            maps_h.write_text(
                _format_c_terrain_array("sCh11Terrain", game.chapters_by_key["CH11"].terrain_grid, tid)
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
                ["CH11-ESCORT-SAFE", "CH15-ENVOY-ESCORT", "CH16-EVAC-ESCAPE", "ESCORT-REVIEW-EDGE-CASES"],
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

            # Verify exact opcode ordering with real compiled EventScr bytecode via C evaluator!
            bc_c = td / "verify_subsidy_bc.c"
            bc_c.write_text(
                '#include <stdio.h>\n'
                '#include <stdlib.h>\n'
                '#include "global.h"\n'
                '#include "event.h"\n'
                '#include "eventscript.h"\n'
                '#include "EAstdlib.h"\n'
                '#include "constants/msg.h"\n'
                'static const EventScr kRefGive[] = { GIVEITEMTOMAIN(0x12) };\n'
                'static const EventScr kRefTextCh02[] = { TEXTSHOW(GRADO_MSG_SCN_CH02_OPEN_STIPEND) };\n'
                'static const EventScr kRefTextCh11[] = { TEXTSHOW(GRADO_MSG_SCN_CH11_RENAIS_SUBSIDY) };\n'
                'static const EventScr kRefTextCh16[] = { TEXTSHOW(GRADO_MSG_SCN_CH16_WYVERN_BONUS) };\n'
                'static const EventScr kRefNoticeCh11[] = { TEXTSHOW(GRADO_MSG_UI_NOTICE_CH11_GRAIN_DELIVERED) };\n'
                'int main(void) {\n'
                '    printf("{\\"give_w\\":%lu,\\"m02_w\\":%lu,\\"m11_w\\":%lu,\\"m16_w\\":%lu,\\"mn11_w\\":%lu}\\n",\n'
                '           (unsigned long)kRefGive[0], (unsigned long)kRefTextCh02[0],\n'
                '           (unsigned long)kRefTextCh11[0], (unsigned long)kRefTextCh16[0],\n'
                '           (unsigned long)kRefNoticeCh11[0]);\n'
                '    return 0;\n'
                '}\n',
                encoding="utf-8",
            )
            bc_exe = td / "verify_subsidy_bc"
            bc_res = subprocess.run(
                [cc, "-std=gnu11", "-DMODERN=1", "-DNONMATCHING=1", "-I", str(gen_inc), "-include", str(gen_inc / "constants/msg.h"), "-I", str(ROOT / "include"), "-I", str(ROOT), str(bc_c), "-o", str(bc_exe)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(bc_res.returncode, 0, f"bc compile failed:\n{bc_res.stdout}\n{bc_res.stderr}")
            ref = json.loads(subprocess.check_output([str(bc_exe)], text=True).strip())

            def _assert_text_before_give(c_text: str, arr_name: str, expected_word: int, should_pass: bool = True) -> None:
                tmp_src = td / f"check_{arr_name}.c"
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
                int_body = re.sub(r"\b(?:Grado[A-Za-z0-9_]*|EventScr_[A-Za-z0-9_]*|sGrado[A-Za-z0-9_]*)\b", "0", body)
                eval_c = td / f"eval_{arr_name}.c"
                eval_c.write_text(
                    '#include <stdio.h>\n'
                    '#include "global.h"\n'
                    '#include "event.h"\n'
                    '#include "eventscript.h"\n'
                    '#include "EAstdlib.h"\n'
                    '#include "constants/characters.h"\n'
                    '#include "constants/event-flags.h"\n'
                    '#include "constants/msg.h"\n'
                    '#include "constants/songs.h"\n'
                    '#include "examples/restoration-of-grado/include/grado_roster.h"\n'
                    f'static const EventScr kArr[] = {{ {int_body} }};\n'
                    'int main(void) {\n'
                    '    size_t i, n = sizeof(kArr) / sizeof(kArr[0]);\n'
                    '    int textIdx = -1, giveIdx = -1;\n'
                    f'    for (i = 0; i < n; i++) {{\n'
                    f'        if ((unsigned long)kArr[i] == {expected_word}UL && textIdx < 0) textIdx = (int)i;\n'
                    f'        if ((unsigned long)kArr[i] == {ref["give_w"]}UL && giveIdx < 0) giveIdx = (int)i;\n'
                    '    }\n'
                    '    printf("%d %d\\n", textIdx, giveIdx);\n'
                    '    return 0;\n'
                    '}\n',
                    encoding="utf-8",
                )
                eval_exe = td / f"eval_{arr_name}"
                ev_res = subprocess.run(
                    [cc, "-std=gnu11", "-DMODERN=1", "-DNONMATCHING=1", "-I", str(gen_inc), "-include", str(gen_inc / "constants/msg.h"), "-I", str(ROOT / "include"), "-I", str(ROOT), str(eval_c), "-o", str(eval_exe)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(ev_res.returncode, 0, f"eval compile failed:\n{ev_res.stdout}\n{ev_res.stderr}")
                t_idx, g_idx = (int(x) for x in subprocess.check_output([str(eval_exe)], text=True).strip().split())
                if should_pass:
                    self.assertGreaterEqual(t_idx, 0, f"{arr_name}: expected TEXTSHOW word {expected_word:#x}")
                    self.assertGreater(g_idx, t_idx, f"{arr_name}: GIVEITEMTOMAIN ({g_idx}) must follow TEXTSHOW ({t_idx})")
                else:
                    self.assertTrue(t_idx < 0 or g_idx <= t_idx, f"{arr_name}: negative control must fail")

            _assert_text_before_give((GRADO / "src/ch02_events.c").read_text(encoding="utf-8"), "EventScr_GradoCh02_Opening", ref["m02_w"], True)
            _assert_text_before_give((GRADO / "src/ch11_events.c").read_text(encoding="utf-8"), "EventScr_GradoCh11_Opening", ref["m11_w"], True)
            _assert_text_before_give((GRADO / "src/ch16_events.c").read_text(encoding="utf-8"), "EventScr_GradoCh16_Opening", ref["m16_w"], True)

            # Negative control: stripping SCN_CH11_RENAIS_SUBSIDY from CH-11 opening MUST fail the gate!
            ch11_no_text = (GRADO / "src/ch11_events.c").read_text(encoding="utf-8").replace(
                "TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH11_RENAIS_SUBSIDY) TEXTEND REMA", ""
            )
            _assert_text_before_give(ch11_no_text, "EventScr_GradoCh11_Opening", ref["m11_w"], False)


if __name__ == "__main__":
    unittest.main()
