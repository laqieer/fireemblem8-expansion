#include "global.h"

#include "bm.h"
#include "bmitem.h"
#include "bmmap.h"
#include "bmsave.h"
#include "bmtrap.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "EAstdlib.h"
#include "cp_common.h"
#include "event.h"
#include "eventcall.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "worldmap.h"
#include "constants/backgrounds.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "constants/songs.h"
#include "constants/worldmap.h"
#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"

extern CONST_DATA EventListScr EventScr_CommonPrep[];

/*
 * CH-03: Wyverns Return (DOC-CH03)
 *   - Map: 17x13 graphics/map/layout/grado/CH03.mar (Plateau tileset 1/0/2/3)
 *   - Victory: Rout remaining holdouts / Persuade wavering wyverns
 *   - Cormag auto-joins at opening (forced deploy with Amelia; 7 total slots)
 *   - Cormag talks to Kahn (3,2) OR player reaches Command Banner (8,2) ->
 *     batch faction flip of surviving {X3, X4, Kahn} (exact cardinality 0..3
 *     stored in GRADO_FLAG_CH03_WYVERN_KEPT, idempotent) + triggers Baldric withdrawal
 *   - Baldric (CHAR-BALDRIC, Lv8 Wyvern Rider) withdraws unkillable on faction flip,
 *     HP <= 10, or Turn 8, stopping R1 reinforcements immediately
 *   - Cross-chapter callback: STATE_LEGITIMACY == LOCAL strengthens Oathsworn sway (+1 extra rider)
 *   - 1,500G reorganization grant on chapter clear
 */

static int GradoCh03_IsCoreActive(u8 charId, enum GradoStateSymbol retreatSym)
{
    u16 retired = 0;
    struct Unit * u;

    if (GradoState_ReadSymbol(retreatSym, CHAPTER_L_3, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
        return FALSE;
    u = GetUnitFromCharId(charId);
    if (u == NULL || (u->state & (US_DEAD | US_NOT_DEPLOYED)) != 0)
        return FALSE;
    return TRUE;
}

int GradoCh03_IsCormagActive(void)
{
    return GradoCh03_IsCoreActive(GRADO_CHAR_CORMAG, GRADO_STATE_RETREAT_CORMAG);
}

int GradoCh03_IsDuesselActive(void)
{
    return GradoCh03_IsCoreActive(GRADO_CHAR_DUESSEL, GRADO_STATE_RETREAT_DUESSEL);
}

int GradoCh03_IsKnollActive(void)
{
    return GradoCh03_IsCoreActive(GRADO_CHAR_KNOLL, GRADO_STATE_RETREAT_KNOLL);
}

int GradoCh03_IsNatashaActive(void)
{
    return GradoCh03_IsCoreActive(GRADO_CHAR_NATASHA, GRADO_STATE_RETREAT_NATASHA);
}

static const struct UnitDefinition sGradoCh03PlayerDeploySlots[] = {
    {
        .charIndex = GRADO_CHAR_CORMAG,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_BLUE,
        .level = 9,
        .xPosition = 8,
        .yPosition = 9,
        .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 7,
        .yPosition = 10,
        .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_DUESSEL,
        .classIndex = CLASS_GREAT_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 8,
        .xPosition = 8,
        .yPosition = 10,
        .items = { ITEM_SWORD_STEEL, ITEM_AXE_STEEL, ITEM_LANCE_SILVER, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_NATASHA,
        .classIndex = CLASS_CLERIC,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 9,
        .yPosition = 10,
        .items = { ITEM_STAFF_HEAL },
    },
    {
        .charIndex = GRADO_CHAR_KNOLL,
        .classIndex = CLASS_SHAMAN,
        .allegiance = FACTION_ID_BLUE,
        .level = 9,
        .xPosition = 7,
        .yPosition = 11,
        .items = { ITEM_DARK_FLUX, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_REVA,
        .classIndex = CLASS_ARCHER_F,
        .allegiance = FACTION_ID_BLUE,
        .level = 2,
        .xPosition = 8,
        .yPosition = 11,
        .items = { ITEM_BOW_IRON, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_ODO,
        .classIndex = CLASS_ARMOR_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 4,
        .xPosition = 9,
        .yPosition = 11,
        .items = { ITEM_LANCE_IRON, ITEM_VULNERARY },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh03CormagJoin[] = {
    {
        .charIndex = GRADO_CHAR_CORMAG,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_BLUE,
        .level = 9,
        .xPosition = 8,
        .yPosition = 9,
        .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh03FallbackParty[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 7,
        .yPosition = 10,
        .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_DUESSEL,
        .classIndex = CLASS_GREAT_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 8,
        .xPosition = 8,
        .yPosition = 10,
        .items = { ITEM_SWORD_STEEL, ITEM_AXE_STEEL, ITEM_LANCE_SILVER, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_NATASHA,
        .classIndex = CLASS_CLERIC,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 9,
        .yPosition = 10,
        .items = { ITEM_STAFF_HEAL },
    },
    {
        .charIndex = GRADO_CHAR_KNOLL,
        .classIndex = CLASS_SHAMAN,
        .allegiance = FACTION_ID_BLUE,
        .level = 9,
        .xPosition = 7,
        .yPosition = 11,
        .items = { ITEM_DARK_FLUX, ITEM_VULNERARY },
    },
    { 0 },
};

/* Wavering wyvern squad (X3, X4, Kahn): batch-flipped together on Talk or Banner capture. */
static const struct UnitDefinition sGradoCh03WaveringGroup[] = {
    {
        .charIndex = GRADO_CHAR_CH03_WAVERING_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 5,
        .yPosition = 4,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH03_WAVERING_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 4,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_NPC_CH03_KAHN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .xPosition = 3,
        .yPosition = 2,
        .itemDrop = TRUE,
        .items = { ITEM_LANCE_IRON, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh03HoldoutsNormal[] = {
    /* X1: Holdout Wyvern 1 */
    {
        .charIndex = GRADO_CHAR_CH03_HOLDOUT_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .autolevel = TRUE,
        .xPosition = 6,
        .yPosition = 3,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* X2: Holdout Wyvern 2 (Javelin) */
    {
        .charIndex = GRADO_CHAR_CH03_HOLDOUT_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .autolevel = TRUE,
        .xPosition = 10,
        .yPosition = 3,
        .items = { ITEM_LANCE_JAVELIN },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* X5: Camp Archer 1 */
    {
        .charIndex = GRADO_CHAR_CH03_CAMP_ARCHER,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .autolevel = TRUE,
        .xPosition = 4,
        .yPosition = 4,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    /* X6: Camp Archer 2 (drops Hand Axe) */
    {
        .charIndex = GRADO_CHAR_CH03_CAMP_ARCHER,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 11,
        .yPosition = 4,
        .itemDrop = TRUE,
        .items = { ITEM_BOW_STEEL, ITEM_AXE_HANDAXE },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    /* X7: Holdout Wyvern 3 */
    {
        .charIndex = GRADO_CHAR_CH03_HOLDOUT_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 2,
        .items = { ITEM_LANCE_STEEL },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* B: CHAR-BALDRIC (Lv8 Wyvern Rider, withdraws unkillable) */
    {
        .charIndex = GRADO_CHAR_BALDRIC,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .xPosition = 8,
        .yPosition = 1,
        .items = { ITEM_LANCE_STEEL },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh03HoldoutsEasy[] = {
    {
        .charIndex = GRADO_CHAR_CH03_HOLDOUT_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 6,
        .yPosition = 3,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH03_HOLDOUT_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 10,
        .yPosition = 3,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH03_CAMP_ARCHER,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 11,
        .yPosition = 4,
        .itemDrop = TRUE,
        .items = { ITEM_BOW_IRON, ITEM_AXE_HANDAXE },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_BALDRIC,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .xPosition = 8,
        .yPosition = 1,
        .items = { ITEM_LANCE_STEEL },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh03LocalExtraHoldout[] = {
    {
        .charIndex = GRADO_CHAR_CH03_HOLDOUT_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 2,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh03HardExtraHoldout[] = {
    {
        .charIndex = GRADO_CHAR_CH03_HOLDOUT_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 7,
        .yPosition = 1,
        .items = { ITEM_LANCE_STEEL },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

void GradoCh03_EnforcePreRetreat(void)
{
    static const struct {
        u8 charId;
        enum GradoStateSymbol sym;
    } kAxes[4] = {
        { GRADO_CHAR_DUESSEL, GRADO_STATE_RETREAT_DUESSEL },
        { GRADO_CHAR_KNOLL,   GRADO_STATE_RETREAT_KNOLL },
        { GRADO_CHAR_CORMAG,  GRADO_STATE_RETREAT_CORMAG },
        { GRADO_CHAR_NATASHA, GRADO_STATE_RETREAT_NATASHA },
    };
    int i;

    for (i = 0; i < 4; i++)
    {
        u16 retired = 0;
        if (GradoState_ReadSymbol(kAxes[i].sym, CHAPTER_L_3, &retired)
            == GRADO_STATE_VALUE_VALID && retired != 0)
        {
            struct Unit * u = GetUnitFromCharId(kAxes[i].charId);
            if (u != NULL)
                u->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
        }
    }
}

void GradoCh03_InitOpeningState(void)
{
    u16 leg = GRADO_LEGITIMACY_COUNCIL;

    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh03FallbackParty);

    /* Cormag always auto-joins at CH-03 opening unless already retired. */
    if (GetUnitFromCharId(GRADO_CHAR_CORMAG) == NULL)
        Grado_LoadUnitsSafe(sGradoCh03CormagJoin);

    GradoCh03_EnforcePreRetreat();

    if (GetUnitFromCharId(GRADO_CHAR_BALDRIC) == NULL
        && !CheckFlag(EVFLAG_TMP(19)))
    {
        Grado_LoadEnemyUnits(sGradoCh03WaveringGroup);
        Grado_LoadEnemyUnits(Grado_IsEasyMode() ? sGradoCh03HoldoutsEasy : sGradoCh03HoldoutsNormal);
        if (Grado_IsHardMode())
            Grado_LoadUnitsSafe(sGradoCh03HardExtraHoldout);
        if (GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_3, &leg)
            == GRADO_STATE_VALUE_VALID && leg == GRADO_LEGITIMACY_LOCAL)
        {
            Grado_LoadUnitsSafe(sGradoCh03LocalExtraHoldout);
        }
    }

    gPlaySt.xCursor = 8;
    gPlaySt.yCursor = 9;
    SetCursorMapPosition(8, 9);
    Grado_RefreshMapUnits();
}

void GradoCh03_RecordReinforceWarn(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH03_WARN, CHAPTER_L_3, 1);
}

void GradoCh03_RecordOmenFlag(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH03_OMEN, CHAPTER_L_3, 1);
}

void GradoCh03_CanActiveBlueCaptureBanner(void)
{
    if (gActiveUnit != NULL
        && UNIT_FACTION(gActiveUnit) == FACTION_BLUE
        && !CheckFlag(EVFLAG_TMP(21)))
    {
        SetFlag(EVFLAG_TMP(21));
        gEventSlots[EVT_SLOT_C] = 1;
        return;
    }
    gEventSlots[EVT_SLOT_C] = 0;
}

static int GradoCh03_IsBaldricActive(void)
{
    struct Unit * baldric;

    if (CheckFlag(EVFLAG_TMP(19)))
        return FALSE;

    baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
    if (baldric == NULL || (baldric->state & (US_DEAD | US_NOT_DEPLOYED)) != 0 || baldric->curHP <= 0)
        return FALSE;

    return TRUE;
}

static int GradoCh03_CanSpawnReinforceWave(int turnNumber)
{
    int waveIdx = 0;
    int waveFlag = 0;

    if (!GradoCh03_IsBaldricActive())
        return FALSE;

    if (turnNumber == 3)      { waveIdx = 0; waveFlag = EVFLAG_TMP(22); }
    else if (turnNumber == 5) { waveIdx = 1; waveFlag = EVFLAG_TMP(23); }
    else if (turnNumber == 7) { waveIdx = 2; waveFlag = EVFLAG_TMP(24); }
    else return FALSE;

    if (Grado_IsEasyMode() && waveIdx > 0)
        return FALSE;
    if (CheckFlag(waveFlag))
        return FALSE;

    return TRUE;
}

static void GradoCh03_SlotCCanWarnTurn3(void)
{
    u16 warned = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH03_WARN, CHAPTER_L_3, &warned)
            == GRADO_STATE_VALUE_VALID && warned != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    gEventSlots[EVT_SLOT_C] = GradoCh03_CanSpawnReinforceWave(3) ? 1 : 0;
}

/*
 * Batch faction flip for the wavering wyvern squad {X3, X4, Kahn}.
 *   - Idempotent: repeat calls do NOT double-count GRADO_FLAG_CH03_WYVERN_KEPT.
 *   - If Kahn is already fallen, no flip occurs (X3/X4 remain red to be routed; returns 0).
 *   - If Kahn is alive, converts surviving {X3, X4, Kahn} out of combat and writes exact
 *     cardinality (1..3) to GRADO_FLAG_CH03_WYVERN_KEPT, sets GRADO_FLAG_CH03_FACTION,
 *     and triggers Baldric's withdrawal condition (1).
 *   - Slot outputs for event scripts:
 *       EVT_SLOT_C = kept count (0..3, idempotent)
 *       EVT_SLOT_7 = 1 if this call resolved the switch for the first time, 0 if already resolved
 *       EVT_SLOT_8 = 1 if Baldric was still active on the map and withdrew during this call, 0 otherwise
 */
int GradoCh03_ApplyFactionSwitch(void)
{
    struct Unit * kahn;
    u16 alreadyFlipped = 0;
    u16 kept = 0;
    int baldricWasActive;
    int i;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH03_FACTION, CHAPTER_L_3, &alreadyFlipped)
        == GRADO_STATE_VALUE_VALID && alreadyFlipped != 0)
    {
        u16 prevKept = 0;
        if (GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &prevKept)
            == GRADO_STATE_VALUE_VALID)
            kept = prevKept;
        gEventSlots[EVT_SLOT_7] = 0;
        gEventSlots[EVT_SLOT_8] = 0;
        gEventSlots[EVT_SLOT_C] = kept;
        return (int)kept;
    }

    kahn = GetUnitFromCharId(GRADO_CHAR_NPC_CH03_KAHN);
    if (kahn == NULL || (kahn->state & (US_DEAD | US_NOT_DEPLOYED)) != 0 || kahn->curHP <= 0)
    {
        GradoState_WriteSymbol(GRADO_FLAG_CH03_FACTION, CHAPTER_L_3, 1);
        GradoState_WriteSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, 0);
        gEventSlots[EVT_SLOT_7] = 1;
        gEventSlots[EVT_SLOT_8] = 0;
        gEventSlots[EVT_SLOT_C] = 0;
        return 0;
    }

    baldricWasActive = GradoCh03_IsBaldricActive();

    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u) || (u->state & US_DEAD) != 0)
            continue;
        if (u->pCharacterData->number == GRADO_CHAR_CH03_WAVERING_WYVERN
            || u->pCharacterData->number == GRADO_CHAR_NPC_CH03_KAHN)
        {
            if (kept < 3)
                kept++;
            ClearUnit(u);
        }
    }

    if (kept > 0)
        Grado_RefreshMapUnits();
    GradoState_WriteSymbol(GRADO_FLAG_CH03_FACTION, CHAPTER_L_3, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, kept);
    GradoCh03_WithdrawBaldric();
    gEventSlots[EVT_SLOT_7] = 1;
    gEventSlots[EVT_SLOT_8] = baldricWasActive ? 1 : 0;
    gEventSlots[EVT_SLOT_C] = kept;
    return (int)kept;
}

void GradoCh03_WithdrawBaldric(void)
{
    struct Unit * baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);

    /* During a battle defeat event, leave pCharacterData intact until
     * BattleApplyGameStateUpdates/KillUnitOnCombatDeath finishes cleanup. */
    if (baldric != NULL && !BattleEventEngineExists())
    {
        ClearUnit(baldric);
        Grado_RefreshMapUnits();
    }
    SetFlag(EVFLAG_TMP(19));
    GradoState_WriteSymbol(GRADO_FLAG_CH03_BALDRIC_GONE, CHAPTER_L_3, 1);
}

static void GradoCh03_SlotCBaldricNeedsWithdraw(void)
{
    gEventSlots[EVT_SLOT_C] = CheckFlag(EVFLAG_TMP(19)) ? 0 : 1;
}

CONST_DATA EventScr EventScr_GradoCh03_BaldricWithdraw[] = {
    EVBIT_MODIFY(0x3)
    ASMC(GradoCh03_SlotCBaldricNeedsWithdraw)
    BEQ(0x0, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW)
    TEXTEND
    REMA
    ASMC(GradoCh03_WithdrawBaldric)
LABEL(0x0)
    ENDA
};

void GradoCh03_CheckBaldricWithdraw(void)
{
    struct Unit * baldric;
    int threshold = Grado_IsEasyMode() ? 14 : 10;

    gEventSlots[EVT_SLOT_C] = 0;
    if (CheckFlag(EVFLAG_TMP(19)))
        return;

    baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
    if (baldric == NULL || (baldric->state & (US_DEAD | US_NOT_DEPLOYED)) != 0 || baldric->curHP <= 0)
    {
        GradoCh03_WithdrawBaldric();
        return;
    }

    if (baldric->curHP <= threshold || gPlaySt.chapterTurnNumber >= 8)
    {
        GradoCh03_WithdrawBaldric();
        gEventSlots[EVT_SLOT_C] = 1;
    }
}

void GradoCh03_SpawnReinforceWave(int turnNumber)
{
    int waveIdx = 0;
    int waveFlag = 0;
    int lvl;
    struct UnitDefinition wave[4];
    int n = 0;

    if (!GradoCh03_CanSpawnReinforceWave(turnNumber))
        return;

    if (turnNumber == 3)      { waveIdx = 0; waveFlag = EVFLAG_TMP(22); }
    else if (turnNumber == 5) { waveIdx = 1; waveFlag = EVFLAG_TMP(23); }
    else                      { waveIdx = 2; waveFlag = EVFLAG_TMP(24); }

    lvl = 5 + (Grado_IsHardMode() ? (waveIdx * 2) : (Grado_IsEasyMode() ? 0 : waveIdx));

    CpuFill16(0, wave, sizeof(wave));
    wave[n].charIndex = GRADO_CHAR_CH03_HOLDOUT_WYVERN;
    wave[n].classIndex = CLASS_WYVERN_RIDER;
    wave[n].allegiance = FACTION_ID_RED;
    wave[n].level = (u8)lvl;
    wave[n].autolevel = TRUE;
    wave[n].xPosition = 7;
    wave[n].yPosition = 0;
    wave[n].items[0] = ITEM_LANCE_IRON;
    n++;

    wave[n].charIndex = GRADO_CHAR_CH03_HOLDOUT_WYVERN;
    wave[n].classIndex = CLASS_WYVERN_RIDER;
    wave[n].allegiance = FACTION_ID_RED;
    wave[n].level = (u8)lvl;
    wave[n].autolevel = TRUE;
    wave[n].xPosition = 8;
    wave[n].yPosition = 0;
    wave[n].items[0] = ITEM_LANCE_IRON;
    n++;

    if (Grado_IsHardMode())
    {
        wave[n].charIndex = GRADO_CHAR_CH03_CAMP_ARCHER;
        wave[n].classIndex = CLASS_ARCHER;
        wave[n].allegiance = FACTION_ID_RED;
        wave[n].level = (u8)lvl;
        wave[n].autolevel = TRUE;
        wave[n].xPosition = 6;
        wave[n].yPosition = 0;
        wave[n].items[0] = ITEM_BOW_IRON;
        n++;
    }

    if (Grado_LoadUnitsSafe(wave) > 0)
        SetFlag(waveFlag);
}

static int GradoCh03_RecordClearCore(int payGoldNow)
{
    u16 cleared = 0;
    int gold = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH03_CLEAR, CHAPTER_L_3, &cleared)
        != GRADO_STATE_VALUE_VALID || cleared == 0)
    {
        gold = 1500;
        if (payGoldNow)
            gPlaySt.partyGoldAmount += (u32)gold;
        GradoState_WriteSymbol(GRADO_FLAG_CH03_CLEAR, CHAPTER_L_3, 1);
    }

    gGMData.nodes[NODE_BORGO_RIDGE].state = GM_NODE_STATE_VALID;
    gGMData.nodes[NODE_ZAHA_WOODS].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
    gGMData.units[0].location = NODE_ZAHA_WOODS;
    return gold;
}

static void GradoCh03_RecordClearForEvent(void)
{
    int gold = GradoCh03_RecordClearCore(FALSE);

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh03_RecordClear(void)
{
    (void)GradoCh03_RecordClearCore(TRUE);
}

static void GradoCh03_SlotCIsLocal(void)
{
    u16 leg = GRADO_LEGITIMACY_COUNCIL;

    if (GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_3, &leg)
        == GRADO_STATE_VALUE_VALID && leg == GRADO_LEGITIMACY_LOCAL)
        gEventSlots[EVT_SLOT_C] = 1;
    else
        gEventSlots[EVT_SLOT_C] = 0;
}

static void GradoCh03_SlotCWyvernsHigh(void)
{
    u16 kept = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH03_WYVERN_KEPT, CHAPTER_L_3, &kept)
        == GRADO_STATE_VALUE_VALID && kept >= 2)
        gEventSlots[EVT_SLOT_C] = 1;
    else
        gEventSlots[EVT_SLOT_C] = 0;
}

static void GradoCh03_SpawnTurn3(void) { GradoCh03_SpawnReinforceWave(3); }
static void GradoCh03_SpawnTurn5(void) { GradoCh03_SpawnReinforceWave(5); }
static void GradoCh03_SpawnTurn7(void) { GradoCh03_SpawnReinforceWave(7); }

static CONST_DATA EventScr EventScr_GradoCh03_Opening[] = {
    MUSC(SONG_INDIGNATION)
    ASMC(GradoCh03_InitOpeningState)
    REMOVEPORTRAITS
    BACG(BG_FORT)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_OPEN_01_NARRATION)
    TEXTEND
    REMA
    MUSC(SONG_COMRADES)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_OPEN_01_TALK)
    TEXTEND
    REMA
    MUSC(SONG_INDIGNATION)
    ASMC(GradoCh03_SlotCIsLocal)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_OPEN_01_LOCAL)
    TEXTEND
    REMA
LABEL(0x1)
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh03_InitOpeningState)
    FADU(16)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh03_TalkKahn[] = {
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_TALK_KAHN)
    TEXTEND
    REMA
    ASMC(GradoCh03_ApplyFactionSwitch)
    BEQ(0x1, EVT_SLOT_7, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_FACTION_SWITCH_ALIVE)
    TEXTEND
    REMA
    BEQ(0x1, EVT_SLOT_8, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh03_TalkKahnByAmelia[] = {
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_TALK_KAHN_AMELIA)
    TEXTEND
    REMA
    ASMC(GradoCh03_ApplyFactionSwitch)
    BEQ(0x1, EVT_SLOT_7, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_FACTION_SWITCH_ALIVE)
    TEXTEND
    REMA
    BEQ(0x1, EVT_SLOT_8, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh03_CaptureBanner[] = {
    ASMC(GradoCh03_CanActiveBlueCaptureBanner)
    BEQ(0x2, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh03_RecordOmenFlag)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_OMEN_BANNER)
    TEXTEND
    REMA
    ASMC(GradoCh03_ApplyFactionSwitch)
    BEQ(0x2, EVT_SLOT_7, EVT_SLOT_0)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_FACTION_SWITCH_ALIVE)
    TEXTEND
    REMA
    BEQ(0x2, EVT_SLOT_8, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_FACTION_SWITCH_KAHN_FALLEN)
    TEXTEND
    REMA
LABEL(0x2)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh03_Turn2Warn[] = {
    ASMC(GradoCh03_SlotCCanWarnTurn3)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh03_RecordReinforceWarn)
    SVAL(EVT_SLOT_2, GRADO_CHAR_BALDRIC)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_BALDRIC)
    CUMO_CHAR(GRADO_CHAR_BALDRIC)
    STAL(45)
    CURE
LABEL(0x30)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_REINFORCE_WARN)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh03_Turn3R1[] = { ASMC(GradoCh03_SpawnTurn3) EVBIT_T(7) ENDA };
static CONST_DATA EventScr EventScr_GradoCh03_Turn5R1[] = { ASMC(GradoCh03_SpawnTurn5) EVBIT_T(7) ENDA };
static CONST_DATA EventScr EventScr_GradoCh03_Turn7R1[] = { ASMC(GradoCh03_SpawnTurn7) EVBIT_T(7) ENDA };

static void GradoCh03_ShouldBaldricWithdraw(void)
{
    struct Unit * baldric;
    int threshold = Grado_IsEasyMode() ? 14 : 10;

    gEventSlots[EVT_SLOT_C] = 0;
    if (CheckFlag(EVFLAG_TMP(19)))
        return;

    baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
    if (baldric == NULL || (baldric->state & (US_DEAD | US_NOT_DEPLOYED)) != 0 || baldric->curHP <= 0)
    {
        GradoCh03_WithdrawBaldric();
        return;
    }

    if (baldric->curHP <= threshold || gPlaySt.chapterTurnNumber >= 8)
        gEventSlots[EVT_SLOT_C] = 1;
}

static CONST_DATA EventScr EventScr_GradoCh03_PostAction[] = {
    ASMC(GradoCh03_ShouldBaldricWithdraw)
    BEQ(0x0, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_2, GRADO_CHAR_BALDRIC)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_BALDRIC)
    CUMO_CHAR(GRADO_CHAR_BALDRIC)
    STAL(30)
    CURE
LABEL(0x1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_BALDRIC_WITHDRAW)
    TEXTEND
    REMA
    DISA(GRADO_CHAR_BALDRIC)
    ASMC(GradoCh03_WithdrawBaldric)
LABEL(0x0)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh03_Ending[] = {
    MUSC(SONG_VICTORY)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_FORT_SUNSET)
    FADU(16)
    ASMC(GradoCh03_SlotCWyvernsHigh)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_END_01_HIGH)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_END_01_LOW)
    TEXTEND
    REMA
LABEL(0x2)
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh03_RecordClearForEvent)
    BEQ(0x3, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x3)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_PLAIN_1_SUNSET)
    FADU(16)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH03_END_01_CLOSE)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    MNC2(CHAPTER_L_4)
    ENDA
};

static CONST_DATA EventListScr sGradoCh03TurnEvents[] = {
    TURN(0, EventScr_GradoCh03_Turn2Warn, 2, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh03_Turn3R1, 3, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh03_Turn5R1, 5, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh03_Turn7R1, 7, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh03_PostAction, 8, 0, FACTION_BLUE)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh03CharacterEvents[] = {
    /* Both Cormag and Amelia can speak with Kahn using recruiter-specific dialogue. */
    CHAR(EVFLAG_TMP(20), EventScr_GradoCh03_TalkKahn, GRADO_CHAR_CORMAG, GRADO_CHAR_NPC_CH03_KAHN)
    CHAR(EVFLAG_TMP(20), EventScr_GradoCh03_TalkKahnByAmelia, GRADO_CHAR_AMELIA, GRADO_CHAR_NPC_CH03_KAHN)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh03LocationEvents[] = {
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh03MiscEvents[] = {
    AREA(0, EventScr_GradoCh03_CaptureBanner, 8, 2, 8, 2)
    DefeatAll(EventScr_GradoCh03_Ending)
    AFEV(0, EventScr_GradoCh03_PostAction, 0)
    CauseGameOverIfLordDies
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh03EmptyEvents[] = {
    END_MAIN
};

static CONST_DATA u8 sGradoCh03Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh03Events = {
    .turnBasedEvents = sGradoCh03TurnEvents,
    .characterBasedEvents = sGradoCh03CharacterEvents,
    .locationBasedEvents = sGradoCh03LocationEvents,
    .miscBasedEvents = sGradoCh03MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh03EmptyEvents,
    .specialEventsWhenDestSelected = sGradoCh03EmptyEvents,
    .specialEventsAfterUnitMoved = sGradoCh03EmptyEvents,
    .tutorialEvents = NULL,
    .traps = sGradoCh03Traps,
    .extraTrapsInHard = sGradoCh03Traps,
    .playerUnitsInNormal = sGradoCh03PlayerDeploySlots,
    .playerUnitsInHard = sGradoCh03PlayerDeploySlots,
    .playerUnitsChoice1InEncounter = NULL,
    .playerUnitsChoice2InEncounter = NULL,
    .playerUnitsChoice3InEncounter = NULL,
    .enemyUnitsChoice1InEncounter = NULL,
    .enemyUnitsChoice2InEncounter = NULL,
    .enemyUnitsChoice3InEncounter = NULL,
    .beginningSceneEvents = EventScr_GradoCh03_Opening,
    .endingSceneEvents = EventScr_GradoCh03_Ending,
};
