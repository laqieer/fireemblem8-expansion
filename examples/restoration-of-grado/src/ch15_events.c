#include "global.h"

#include "bm.h"
#include "bmitem.h"
#include "bmmenu.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "event.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "uimenu.h"
#include "worldmap.h"
#include "constants/backgrounds.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "constants/songs.h"
#include "EAstdlib.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"

static EWRAM_DATA u16 sGradoCh15PendingMed  = GRADO_RAUSTEN_MED_UNSET;
static EWRAM_DATA u16 sGradoCh15PendingData = GRADO_RAUSTEN_DATA_UNSET;
static EWRAM_DATA u8 sGradoCh15MedGoldArmed = 0;

static const struct UnitDefinition sGradoCh15DeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 16, .xPosition = 2, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 3, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 15, .xPosition = 2, .yPosition = 6 },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 15, .xPosition = 3, .yPosition = 6 },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 16, .xPosition = 2, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_TANA,    .classIndex = CLASS_FALCON_KNIGHT,.allegiance = FACTION_ID_BLUE, .level = 5,  .xPosition = 3, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_ELNA,    .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 4, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_SALEH,   .classIndex = CLASS_SAGE,         .allegiance = FACTION_ID_BLUE, .level = 6,  .xPosition = 4, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_GERIK,   .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_BLUE, .level = 16, .xPosition = 1, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_ARTUR,   .classIndex = CLASS_MONK,         .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 1, .yPosition = 6 },
    { .charIndex = GRADO_CHAR_VERA,    .classIndex = CLASS_MAGE_F,       .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 1, .yPosition = 8 },
    { 0 },
};

static const struct UnitDefinition sGradoCh15FallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 16, .xPosition = 2, .yPosition = 7, .items = { ITEM_LANCE_SILVER, ITEM_VULNERARY } },
    { 0 },
};

static const struct UnitDefinition sGradoCh15RaustenJoin[] = {
    { .charIndex = GRADO_CHAR_LARACHEL, .classIndex = CLASS_VALKYRIE,  .allegiance = FACTION_ID_BLUE, .level = 3, .xPosition = 5, .yPosition = 7, .items = { ITEM_STAFF_MEND, ITEM_STAFF_RESTORE, ITEM_LIGHT_DIVINE } },
    { .charIndex = GRADO_CHAR_DOZLA,    .classIndex = CLASS_BERSERKER, .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 5, .yPosition = 8, .items = { ITEM_AXE_BATTLEAXE, ITEM_ELIXIR } },
    { 0 },
};

static const struct UnitDefinition sGradoCh15Envoy[] = {
    { .charIndex = GRADO_CHAR_CH15_ENVOY, .classIndex = CLASS_BISHOP, .allegiance = FACTION_ID_GREEN, .level = 6, .xPosition = 6, .yPosition = 7, .items = { ITEM_STAFF_MEND }, .ai = { AI_A_06, GRADO_AI_B_ESCORT_DEST, GRADO_AI_C_NO_RECOVERY, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh15Enemies[] = {
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_FIGHTER,      .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 14, .yPosition = 5,  .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_ARCHER,       .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 18, .yPosition = 12, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_BOSS_CH15_HOLK, .classIndex = CLASS_WARRIOR,      .allegiance = FACTION_ID_RED, .level = 7,  .xPosition = 21, .yPosition = 7, .itemDrop = TRUE, .items = { ITEM_AXE_SILVER, ITEM_BOW_STEEL }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_SOLDIER,      .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 13, .yPosition = 8,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 13, .yPosition = 4,  .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_ARCHER,       .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 15, .yPosition = 7,  .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_MAGE,         .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 15, .yPosition = 10, .items = { ITEM_ANIMA_ELFIRE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_FIGHTER,      .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 16, .yPosition = 3,  .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_CAVALIER,     .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 17, .yPosition = 6,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 17, .yPosition = 9,  .items = { ITEM_DARK_FLUX }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_ARMOR_KNIGHT, .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 18, .yPosition = 4,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 16, .yPosition = 12, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_HERO,         .allegiance = FACTION_ID_RED, .level = 4,  .autolevel = TRUE, .xPosition = 18, .yPosition = 10, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_SNIPER,       .allegiance = FACTION_ID_RED, .level = 4,  .autolevel = TRUE, .xPosition = 16, .yPosition = 1,  .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh15HardExtra[] = {
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_PALADIN,      .allegiance = FACTION_ID_RED, .level = 5,  .autolevel = TRUE, .xPosition = 17, .yPosition = 2,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH15_MILITIA,   .classIndex = CLASS_WARRIOR,      .allegiance = FACTION_ID_RED, .level = 5,  .autolevel = TRUE, .xPosition = 22, .yPosition = 8,  .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const u16 sGradoCh15VendorItems[] = {
    ITEM_STAFF_HEAL, ITEM_STAFF_MEND, ITEM_STAFF_PHYSIC, ITEM_STAFF_RESTORE,
    ITEM_LIGHT_LIGHTNING, ITEM_LIGHT_SHINE, ITEM_VULNERARY, ITEM_ELIXIR, ITEM_CHESTKEY, 0
};

int GradoCh15_IsShopOpen(void)
{
    u16 open = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH15_SHOP_OPEN, GRADO_CHAPTER_CH15, &open)
        == GRADO_STATE_VALUE_VALID && open != 0)
        return TRUE;
    return FALSE;
}

int GradoCh15_IsEnvoyAlive(void)
{
    struct Unit * envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);

    return (UNIT_IS_VALID(envoy) && (envoy->state & US_DEAD) == 0) ? TRUE : FALSE;
}

int GradoCh15_IsEnvoyAtTemple(void)
{
    struct Unit * envoy = GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY);

    if (!UNIT_IS_VALID(envoy) || (envoy->state & US_DEAD) != 0)
        return FALSE;
    if (envoy->xPos >= 20 && envoy->xPos <= 22 && envoy->yPos >= 6 && envoy->yPos <= 8)
        return TRUE;
    if ((envoy->state & US_RESCUED) != 0 && envoy->rescue != 0)
    {
        struct Unit * carrier = GetUnit(envoy->rescue);
        if (UNIT_IS_VALID(carrier) && (carrier->state & US_DEAD) == 0
            && carrier->xPos >= 20 && carrier->xPos <= 22 && carrier->yPos >= 6 && carrier->yPos <= 8)
            return TRUE;
    }
    return FALSE;
}

int GradoCh15_HasEnvoyArrivedAtTemple(void)
{
    u16 safe = 0;

    if (!GradoCh15_IsEnvoyAlive())
        return FALSE;
    if (GradoCh15_IsEnvoyAtTemple())
        return TRUE;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, &safe)
        == GRADO_STATE_VALUE_VALID && safe != 0)
        return TRUE;
    return FALSE;
}

static void GradoCh15_InitOpeningBase(void)
{
    u16 med = GRADO_RAUSTEN_MED_UNSET;

    sGradoCh15MedGoldArmed = 0;
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh15FallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_CH15_ENVOY) == NULL)
    {
        Grado_LoadUnitsSafe(sGradoCh15Envoy);
        GradoState_WriteSymbol(GRADO_FLAG_CH15_ENVOY_ARRIVE, GRADO_CHAPTER_CH15, 1);
    }
    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH15_HOLK) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh15Enemies, GRADO_CHAPTER_CH15);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh15HardExtra, GRADO_CHAPTER_CH15);
    }
    if (GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &med) != GRADO_STATE_VALUE_VALID
        || med != GRADO_RAUSTEN_MED_REFUSE)
        GradoState_WriteSymbol(GRADO_FLAG_CH15_SHOP_OPEN, GRADO_CHAPTER_CH15, 1);

    gPlaySt.xCursor = 2;
    gPlaySt.yCursor = 7;
    SetCursorMapPosition(2, 7);
    Grado_RefreshMapUnits();
}

static void GradoCh15_FinalizeRaustenJoin(void)
{
    struct Unit * larachel;

    if (GetUnitFromCharId(GRADO_CHAR_LARACHEL) == NULL)
        Grado_LoadUnitsSafe(sGradoCh15RaustenJoin);
    larachel = GetUnitFromCharId(GRADO_CHAR_LARACHEL);
    if (UNIT_IS_VALID(larachel) && !(larachel->state & US_DEAD))
    {
        if (larachel->ranks[ITYPE_STAFF] < WPN_EXP_C)
            larachel->ranks[ITYPE_STAFF] = WPN_EXP_C;
        if (larachel->ranks[ITYPE_LIGHT] < WPN_EXP_C)
            larachel->ranks[ITYPE_LIGHT] = WPN_EXP_C;
    }
}

void GradoCh15_InitOpeningState(void)
{
    GradoCh15_InitOpeningBase();
    GradoCh15_FinalizeRaustenJoin();
}

/* Alive-only check used by mid-chapter negotiation (Turn 2 / Talk to envoy). */
void GradoCh15_CheckEscortOutcome(void)
{
    if (!GradoCh15_IsEnvoyAlive())
    {
        ClearFlag(EVFLAG_WIN);
        SetFlag(EVFLAG_GAMEOVER);
        GradoState_WriteSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, 0);
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }
    gEventSlots[EVT_SLOT_C] = 1;
}

/* Turn-9 (after 8 full turns) / ending escort gate: requires the envoy to be alive AND have reached the temple hall. */
void GradoCh15_CheckEndingEscortArrived(void)
{
    if (!GradoCh15_HasEnvoyArrivedAtTemple())
    {
        ClearFlag(EVFLAG_WIN);
        SetFlag(EVFLAG_GAMEOVER);
        GradoState_WriteSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, 0);
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }
    gEventSlots[EVT_SLOT_C] = 1;
}

/* DefeatAll escort gate:
 *   - 2: envoy dead -> Game Over
 *   - 0: envoy alive but unescorted -> keep chapter active until temple arrival or Turn 9 (8-turn deadline)
 *   - 1: envoy alive and arrived at temple -> allow chapter victory */
void GradoCh15_CheckDefeatAllEscort(void)
{
    if (!GradoCh15_IsEnvoyAlive())
    {
        ClearFlag(EVFLAG_WIN);
        SetFlag(EVFLAG_GAMEOVER);
        GradoState_WriteSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, 0);
        gEventSlots[EVT_SLOT_C] = 2;
        return;
    }
    if (!GradoCh15_HasEnvoyArrivedAtTemple())
    {
        ClearFlag(EVFLAG_WIN);
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }
    gEventSlots[EVT_SLOT_C] = 1;
}

void GradoCh15_CheckPostAction(void)
{
    u16 arrived = 0;

    gEventSlots[EVT_SLOT_C] = 0;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH15_ENVOY_ARRIVE, GRADO_CHAPTER_CH15, &arrived)
        == GRADO_STATE_VALUE_VALID && arrived != 0)
    {
        if (!GradoCh15_IsEnvoyAlive())
        {
            ClearFlag(EVFLAG_WIN);
            SetFlag(EVFLAG_GAMEOVER);
            GradoState_WriteSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, 0);
            gEventSlots[EVT_SLOT_C] = 1;
        }
    }
}

void GradoCh15_CheckTempleArrival(void)
{
    int envoyEntering = 0;

    gEventSlots[EVT_SLOT_C] = 0;
    if (!GradoCh15_IsEnvoyAlive())
        return;
    if (!UNIT_IS_VALID(gActiveUnit)
        || gActiveUnit->xPos < 20 || gActiveUnit->xPos > 22
        || gActiveUnit->yPos < 6 || gActiveUnit->yPos > 8)
        return;

    if (gActiveUnit->pCharacterData->number == GRADO_CHAR_CH15_ENVOY)
    {
        envoyEntering = 1;
    }
    else if (UNIT_FACTION(gActiveUnit) == FACTION_BLUE
        && (gActiveUnit->state & US_RESCUING) != 0 && gActiveUnit->rescue != 0)
    {
        struct Unit * rescued = GetUnit(gActiveUnit->rescue);
        if (UNIT_IS_VALID(rescued) && rescued->pCharacterData->number == GRADO_CHAR_CH15_ENVOY)
            envoyEntering = 1;
    }

    if (envoyEntering)
    {
        GradoState_WriteSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, 1);
        if (!CheckFlag(EVFLAG_TMP(22)))
        {
            SetFlag(EVFLAG_TMP(22));
            gEventSlots[EVT_SLOT_C] = 1;
        }
    }
}

static int GradoCh15_ClaimChestGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH15_CHEST, GRADO_CHAPTER_CH15, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;
    GradoState_WriteSymbol(GRADO_FLAG_CH15_CHEST, GRADO_CHAPTER_CH15, 1);
    return 1200;
}

static void GradoCh15_ClaimChestGold(void)
{
    int gold = GradoCh15_ClaimChestGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh15_OpenChestPhysic(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh15_ClaimChestGoldCore();
}

void GradoCh15_RecordOmen(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH15_OMEN, GRADO_CHAPTER_CH15, 1);
}

static int GradoCh15_RaustenMedGoldAmount(u16 choice)
{
    return (choice == GRADO_RAUSTEN_MED_FULL) ? 1500 : 0;
}

/* TEST-CHOICE-DUAL Sub-Choice 1 (STATE-RAUSTEN-MED, led by Natasha):
 *   - Independent of STATE-RAUSTEN-DATA!
 *   - If Natasha is retired at-event, sets GRADO_FLAG_CH15_MED_NATASHA_ABSENT=1 and substitutes LIMITED.
 *   - Once written, idempotent (later Natasha retirement NEVER rewrites a prior valid outcome!).
 *   - FULL grants +1,500G once; REFUSE closes GRADO_FLAG_CH15_SHOP_OPEN=0. */
static void GradoCh15_ApplyRaustenMedChoiceCore(u16 choice, int payGoldNow)
{
    u16 existing = GRADO_RAUSTEN_MED_UNSET;
    u16 natRet = 0;

    if (GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &existing) == GRADO_STATE_VALUE_VALID
        && existing != GRADO_RAUSTEN_MED_UNSET)
    {
        gEventSlots[EVT_SLOT_C] = existing;
        return;
    }

    GradoState_ReadSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CH15, &natRet);
    if (natRet != 0)
    {
        GradoState_WriteSymbol(GRADO_FLAG_CH15_MED_NATASHA_ABSENT, GRADO_CHAPTER_CH15, 1);
        choice = GRADO_RAUSTEN_MED_LIMITED;
    }
    else if (choice < GRADO_RAUSTEN_MED_FULL || choice > GRADO_RAUSTEN_MED_REFUSE)
    {
        choice = GRADO_RAUSTEN_MED_LIMITED;
    }

    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, choice);
    if (choice == GRADO_RAUSTEN_MED_REFUSE)
        GradoState_WriteSymbol(GRADO_FLAG_CH15_SHOP_OPEN, GRADO_CHAPTER_CH15, 0);
    if (payGoldNow)
    {
        if (!CheckFlag(EVFLAG_TMP(29)))
        {
            gPlaySt.partyGoldAmount += (u32)GradoCh15_RaustenMedGoldAmount(choice);
            SetFlag(EVFLAG_TMP(29));
        }
        sGradoCh15MedGoldArmed = 0;
    }
    else
    {
        sGradoCh15MedGoldArmed = 1;
    }
    gEventSlots[EVT_SLOT_C] = choice;
}

void GradoCh15_ApplyRaustenMedChoice(u16 choice)
{
    GradoCh15_ApplyRaustenMedChoiceCore(choice, TRUE);
}

static void GradoCh15_ClaimRaustenMedGold(void)
{
    u16 choice = GRADO_RAUSTEN_MED_UNSET;
    u16 cleared = 0;
    int gold = 0;

    if (sGradoCh15MedGoldArmed != 0
        && !CheckFlag(EVFLAG_TMP(29))
        && (GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &cleared)
                != GRADO_STATE_VALUE_VALID || cleared == 0)
        && GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &choice) == GRADO_STATE_VALUE_VALID
        && choice >= GRADO_RAUSTEN_MED_FULL && choice <= GRADO_RAUSTEN_MED_REFUSE)
    {
        gold = GradoCh15_RaustenMedGoldAmount(choice);
        SetFlag(EVFLAG_TMP(29));
    }
    sGradoCh15MedGoldArmed = 0;
    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

/* TEST-CHOICE-DUAL Sub-Choice 2 (STATE-RAUSTEN-DATA, led by Knoll):
 *   - Independent of STATE-RAUSTEN-MED!
 *   - If Knoll is retired at-event, sets GRADO_FLAG_CH15_DATA_KNOLL_ABSENT=1 and substitutes JOINT.
 *   - Once written, idempotent (later Knoll retirement NEVER rewrites a prior valid outcome!). */
void GradoCh15_ApplyRaustenDataChoice(u16 choice)
{
    u16 existing = GRADO_RAUSTEN_DATA_UNSET;
    u16 knollRet = 0;

    if (GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &existing) == GRADO_STATE_VALUE_VALID
        && existing != GRADO_RAUSTEN_DATA_UNSET)
    {
        gEventSlots[EVT_SLOT_C] = existing;
        return;
    }

    GradoState_ReadSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH15, &knollRet);
    if (knollRet != 0)
    {
        GradoState_WriteSymbol(GRADO_FLAG_CH15_DATA_KNOLL_ABSENT, GRADO_CHAPTER_CH15, 1);
        choice = GRADO_RAUSTEN_DATA_JOINT;
    }
    else if (choice < GRADO_RAUSTEN_DATA_SURRENDER || choice > GRADO_RAUSTEN_DATA_RETAIN)
    {
        choice = GRADO_RAUSTEN_DATA_JOINT;
    }

    GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, choice);
    gEventSlots[EVT_SLOT_C] = choice;
}

void GradoCh15_SelectPendingMed(u16 choice)
{
    sGradoCh15PendingMed = (choice >= GRADO_RAUSTEN_MED_FULL && choice <= GRADO_RAUSTEN_MED_REFUSE) ? choice : GRADO_RAUSTEN_MED_UNSET;
    gEventSlots[EVT_SLOT_C] = sGradoCh15PendingMed;
}

static int GradoCh15_ConfirmPendingMedCore(int confirmed, int payGoldNow)
{
    if (confirmed && sGradoCh15PendingMed >= GRADO_RAUSTEN_MED_FULL && sGradoCh15PendingMed <= GRADO_RAUSTEN_MED_REFUSE)
    {
        u16 c = sGradoCh15PendingMed;
        sGradoCh15PendingMed = GRADO_RAUSTEN_MED_UNSET;
        GradoCh15_ApplyRaustenMedChoiceCore(c, payGoldNow);
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }
    sGradoCh15PendingMed = GRADO_RAUSTEN_MED_UNSET;
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

int GradoCh15_ConfirmPendingMed(int confirmed)
{
    return GradoCh15_ConfirmPendingMedCore(confirmed, TRUE);
}

void GradoCh15_SelectPendingData(u16 choice)
{
    sGradoCh15PendingData = (choice >= GRADO_RAUSTEN_DATA_SURRENDER && choice <= GRADO_RAUSTEN_DATA_RETAIN) ? choice : GRADO_RAUSTEN_DATA_UNSET;
    gEventSlots[EVT_SLOT_C] = sGradoCh15PendingData;
}

int GradoCh15_ConfirmPendingData(int confirmed)
{
    if (confirmed && sGradoCh15PendingData >= GRADO_RAUSTEN_DATA_SURRENDER && sGradoCh15PendingData <= GRADO_RAUSTEN_DATA_RETAIN)
    {
        u16 c = sGradoCh15PendingData;
        sGradoCh15PendingData = GRADO_RAUSTEN_DATA_UNSET;
        GradoCh15_ApplyRaustenDataChoice(c);
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }
    sGradoCh15PendingData = GRADO_RAUSTEN_DATA_UNSET;
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

static int GradoCh15_RecordClearCore(int payGoldNow)
{
    u16 med = GRADO_RAUSTEN_MED_UNSET, data = GRADO_RAUSTEN_DATA_UNSET, cleared = 0;
    int gold = 0;

    /* Escort failure gate: never record SAFE/CLEAR unless the Rausten envoy is alive and reached the temple. */
    if (!GradoCh15_HasEnvoyArrivedAtTemple())
    {
        ClearFlag(EVFLAG_WIN);
        SetFlag(EVFLAG_GAMEOVER);
        GradoState_WriteSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, 0);
        return 0;
    }

    GradoState_WriteSymbol(GRADO_FLAG_CH15_ENVOY_SAFE, GRADO_CHAPTER_CH15, 1);

    if (GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &med) != GRADO_STATE_VALUE_VALID
        || med == GRADO_RAUSTEN_MED_UNSET)
        GradoCh15_ApplyRaustenMedChoiceCore(GRADO_RAUSTEN_MED_LIMITED, payGoldNow);
    if (GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &data) != GRADO_STATE_VALUE_VALID
        || data == GRADO_RAUSTEN_DATA_UNSET)
        GradoCh15_ApplyRaustenDataChoice(GRADO_RAUSTEN_DATA_JOINT);

    if (GradoState_ReadSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, &cleared) != GRADO_STATE_VALUE_VALID || cleared == 0)
    {
        gold = 800;
        if (payGoldNow)
            gPlaySt.partyGoldAmount += (u32)gold;
        GradoState_WriteSymbol(GRADO_FLAG_CH15_CLEAR, GRADO_CHAPTER_CH15, 1);
    }
    return gold;
}

static void GradoCh15_RecordClearForEvent(void)
{
    int gold = GradoCh15_RecordClearCore(FALSE);

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh15_RecordClear(void)
{
    (void)GradoCh15_RecordClearCore(TRUE);
}

static u8 GradoCh15_SelMedFull(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh15_SelectPendingMed(GRADO_RAUSTEN_MED_FULL);    return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh15_SelMedLim(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh15_SelectPendingMed(GRADO_RAUSTEN_MED_LIMITED); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh15_SelMedRef(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh15_SelectPendingMed(GRADO_RAUSTEN_MED_REFUSE);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh15_ConfMedY(struct MenuProc * m, struct MenuItemProc * it)   { (void)m; (void)it; GradoCh15_ConfirmPendingMedCore(TRUE, FALSE);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh15_ConfMedN(struct MenuProc * m, struct MenuItemProc * it)   { (void)m; (void)it; GradoCh15_ConfirmPendingMed(FALSE); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6B | MENU_ACT_END; }
static u8 GradoCh15_SelDatSur(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh15_SelectPendingData(GRADO_RAUSTEN_DATA_SURRENDER); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh15_SelDatJnt(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh15_SelectPendingData(GRADO_RAUSTEN_DATA_JOINT);     return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh15_SelDatRet(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh15_SelectPendingData(GRADO_RAUSTEN_DATA_RETAIN);    return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh15_ConfDatY(struct MenuProc * m, struct MenuItemProc * it)   { (void)m; (void)it; GradoCh15_ConfirmPendingData(TRUE);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh15_ConfDatN(struct MenuProc * m, struct MenuItemProc * it)   { (void)m; (void)it; GradoCh15_ConfirmPendingData(FALSE); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6B | MENU_ACT_END; }
static u8 GradoCh15_BlockB(struct MenuProc * m, struct MenuItemProc * it)     { (void)m; (void)it; return MENU_ACT_SND6B; }

static CONST_DATA struct MenuItemDef sGradoCh15MedItems[] = {
    { "", GRADO_MSG_CHOICE_CH15_MED_FULL_LABEL,    0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh15_SelMedFull, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH15_MED_LIMITED_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh15_SelMedLim,  NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH15_MED_REFUSE_LABEL,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh15_SelMedRef,  NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh15MedMenuDef = { .rect = { 6, 4, 18, 0 }, .style = 1, .menuItems = sGradoCh15MedItems, .onBPress = GradoCh15_BlockB };
static CONST_DATA struct MenuItemDef sGradoCh15MedConfItems[] = {
    { "", GRADO_MSG_CHOICE_CONFIRM_YES, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh15_ConfMedY, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CONFIRM_NO,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh15_ConfMedN, NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh15MedConfDef = { .rect = { 10, 6, 10, 0 }, .style = 1, .menuItems = sGradoCh15MedConfItems, .onBPress = GradoCh15_ConfMedN };

static CONST_DATA struct MenuItemDef sGradoCh15DataItems[] = {
    { "", GRADO_MSG_CHOICE_CH15_DATA_SURRENDER_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh15_SelDatSur, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH15_DATA_JOINT_LABEL,     0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh15_SelDatJnt, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH15_DATA_RETAIN_LABEL,    0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh15_SelDatRet, NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh15DataMenuDef = { .rect = { 6, 4, 18, 0 }, .style = 1, .menuItems = sGradoCh15DataItems, .onBPress = GradoCh15_BlockB };
static CONST_DATA struct MenuItemDef sGradoCh15DataConfItems[] = {
    { "", GRADO_MSG_CHOICE_CONFIRM_YES, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh15_ConfDatY, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CONFIRM_NO,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh15_ConfDatN, NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh15DataConfDef = { .rect = { 10, 6, 10, 0 }, .style = 1, .menuItems = sGradoCh15DataConfItems, .onBPress = GradoCh15_ConfDatN };

static void GradoCh15_EnsureVisible(void) { SetDispEnable(1, 1, 1, 1, 1); SetBlendConfig(0, 0, 0, 0); }
static void GradoCh15_StartMedMenu(ProcPtr p)  { sGradoCh15PendingMed = GRADO_RAUSTEN_MED_UNSET; StartMenu(&sGradoCh15MedMenuDef, p); }
static void GradoCh15_StartMedConf(ProcPtr p)  { StartMenu(&sGradoCh15MedConfDef, p); }
static void GradoCh15_StartDataMenu(ProcPtr p) { sGradoCh15PendingData = GRADO_RAUSTEN_DATA_UNSET; StartMenu(&sGradoCh15DataMenuDef, p); }
static void GradoCh15_StartDataConf(ProcPtr p) { StartMenu(&sGradoCh15DataConfDef, p); }
static void GradoCh15_CheckNatRet(void) { u16 r = 0; GradoState_ReadSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CH15, &r); gEventSlots[EVT_SLOT_C] = r; }
static void GradoCh15_CheckKnollRet(void) { u16 r = 0; GradoState_ReadSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH15, &r); gEventSlots[EVT_SLOT_C] = r; }
static void GradoCh15_FallbackMed(void) { GradoCh15_ApplyRaustenMedChoice(GRADO_RAUSTEN_MED_LIMITED); }
static void GradoCh15_FallbackData(void) { GradoCh15_ApplyRaustenDataChoice(GRADO_RAUSTEN_DATA_JOINT); }
static void GradoCh15_ReadPendingMed(void) { gEventSlots[EVT_SLOT_C] = sGradoCh15PendingMed; }
static void GradoCh15_ReadPendingData(void) { gEventSlots[EVT_SLOT_C] = sGradoCh15PendingData; }
static void GradoCh15_ReadCommittedMed(void) { u16 v = GRADO_RAUSTEN_MED_LIMITED; GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &v); gEventSlots[EVT_SLOT_C] = v; }
static void GradoCh15_ReadCommittedData(void) { u16 v = GRADO_RAUSTEN_DATA_JOINT; GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &v); gEventSlots[EVT_SLOT_C] = v; }
static void GradoCh15_CheckMedCommitted(void)
{
    u16 v = GRADO_RAUSTEN_MED_UNSET;
    gEventSlots[EVT_SLOT_C] = (GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, &v) == GRADO_STATE_VALUE_VALID
        && v != GRADO_RAUSTEN_MED_UNSET) ? 1u : 0u;
}
static void GradoCh15_CheckDataCommitted(void)
{
    u16 v = GRADO_RAUSTEN_DATA_UNSET;
    gEventSlots[EVT_SLOT_C] = (GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH15, &v) == GRADO_STATE_VALUE_VALID
        && v != GRADO_RAUSTEN_DATA_UNSET) ? 1u : 0u;
}

CONST_DATA EventScr EventScr_GradoCh15_GameOverEnvoy[] = {
    ENUF(EVFLAG_WIN)
    ENUT(EVFLAG_GAMEOVER)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh15_Opening[] = {
    MUSC(SONG_SOLVE_THE_RIDDLE)
    ASMC(GradoCh15_InitOpeningBase)
    REMOVEPORTRAITS
    BACG(BG_WHITE_CHAMBER)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_OPEN_01_NARRATION) TEXTEND REMA
    FADI(16)
    CLEAN
    FADU(16)
    MUSC(SONG_COMRADES)
    LOAD1(0x0, sGradoCh15RaustenJoin)
    ENUN
    ASMC(GradoCh15_FinalizeRaustenJoin)
    SVAL(EVT_SLOT_2, GRADO_CHAR_LARACHEL)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_LARACHEL)
    CUMO_CHAR(GRADO_CHAR_LARACHEL)
    STAL(45)
    CURE
LABEL(0x30)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH15_OPEN_01_TALK) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH15_JOIN_RAUSTEN) TEXTEND REMA
    MUSC(SONG_SOLVE_THE_RIDDLE)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_UI_NOTICE_CH15_JOIN_RAUSTEN) TEXTEND REMA
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh15_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh15_ChestPhysic[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHEST) TEXTEND REMA
    ASMC(GradoCh15_ClaimChestGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    SVAL(EVT_SLOT_3, ITEM_STAFF_PHYSIC)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh15_Turn4Omen[] = {
    ASMC(GradoCh15_RecordOmen)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_OMEN) TEXTEND REMA
    EVBIT_T(7) ENDA
};

/* Reusable idempotent dual-choice negotiation sequence:
 * Can trigger mid-chapter (Talk to envoy / Turn 2 / Temple hall arrival) so REFUSE
 * immediately closes the (4,2) temple Vendor during the active chapter, AND acts as
 * an ending fallback if the chapter is cleared before mid-chapter negotiation runs. */
CONST_DATA EventScr EventScr_GradoCh15_DualChoice[] = {
    /* Sub-choice 1: STATE-RAUSTEN-MED (Natasha leads; independent of Knoll) */
    ASMC(GradoCh15_CheckMedCommitted)
    BNE(0x1D, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh15_CheckNatRet)
    BNE(0x19, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_MED_PROMPT) TEXTEND REMA
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    ASMC(GradoCh15_EnsureVisible)
    FADU(16)
LABEL(0x10)
    ASMC(GradoCh15_StartMedMenu)
    ASMC(GradoCh15_ReadPendingMed)
    SVAL(EVT_SLOT_1, GRADO_RAUSTEN_MED_FULL)
    BNE(0x11, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_MED_FULL_CONFIRM) TEXTEND REMA
    GOTO(0x13)
LABEL(0x11)
    SVAL(EVT_SLOT_1, GRADO_RAUSTEN_MED_REFUSE)
    BNE(0x12, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_MED_REFUSE_CONFIRM) TEXTEND REMA
    GOTO(0x13)
LABEL(0x12)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_MED_LIMITED_CONFIRM) TEXTEND REMA
LABEL(0x13)
    ASMC(GradoCh15_StartMedConf)
    BEQ(0x10, EVT_SLOT_C, EVT_SLOT_0)
    EVBIT_MODIFY(0x0)
    GOTO(0x1A)
LABEL(0x19)
    ASMC(GradoCh15_FallbackMed)
LABEL(0x1A)
    ASMC(GradoCh15_ReadCommittedMed)
    SVAL(EVT_SLOT_1, GRADO_RAUSTEN_MED_FULL)
    BNE(0x1B, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_MED_FULL) TEXTEND REMA
    ASMC(GradoCh15_ClaimRaustenMedGold)
    BEQ(0x1D, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
    GOTO(0x1D)
LABEL(0x1B)
    SVAL(EVT_SLOT_1, GRADO_RAUSTEN_MED_REFUSE)
    BNE(0x1C, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_MED_REFUSE) TEXTEND REMA
    GOTO(0x1D)
LABEL(0x1C)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_MED_LIMITED) TEXTEND REMA
LABEL(0x1D)

    /* Sub-choice 2: STATE-RAUSTEN-DATA (Knoll leads; independent of Natasha) */
    ASMC(GradoCh15_CheckDataCommitted)
    BNE(0x2D, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh15_CheckKnollRet)
    BNE(0x29, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_DATA_PROMPT) TEXTEND REMA
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    ASMC(GradoCh15_EnsureVisible)
    FADU(16)
LABEL(0x20)
    ASMC(GradoCh15_StartDataMenu)
    ASMC(GradoCh15_ReadPendingData)
    SVAL(EVT_SLOT_1, GRADO_RAUSTEN_DATA_SURRENDER)
    BNE(0x21, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_DATA_SURRENDER_CONFIRM) TEXTEND REMA
    GOTO(0x23)
LABEL(0x21)
    SVAL(EVT_SLOT_1, GRADO_RAUSTEN_DATA_RETAIN)
    BNE(0x22, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_DATA_RETAIN_CONFIRM) TEXTEND REMA
    GOTO(0x23)
LABEL(0x22)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_DATA_JOINT_CONFIRM) TEXTEND REMA
LABEL(0x23)
    ASMC(GradoCh15_StartDataConf)
    BEQ(0x20, EVT_SLOT_C, EVT_SLOT_0)
    EVBIT_MODIFY(0x0)
    GOTO(0x2A)
LABEL(0x29)
    ASMC(GradoCh15_FallbackData)
LABEL(0x2A)
    ASMC(GradoCh15_ReadCommittedData)
    SVAL(EVT_SLOT_1, GRADO_RAUSTEN_DATA_SURRENDER)
    BNE(0x2B, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_DATA_SURRENDER) TEXTEND REMA
    GOTO(0x2D)
LABEL(0x2B)
    SVAL(EVT_SLOT_1, GRADO_RAUSTEN_DATA_RETAIN)
    BNE(0x2C, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_DATA_RETAIN) TEXTEND REMA
    GOTO(0x2D)
LABEL(0x2C)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_CHOICE_DATA_JOINT) TEXTEND REMA
LABEL(0x2D)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh15_MidNegotiation[] = {
    ASMC(GradoCh15_CheckEscortOutcome)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ENUF(EVFLAG_WIN)
    ENUT(EVFLAG_GAMEOVER)
    CALL(EventScr_GameOver)
    GOTO(0xFF)
LABEL(0x1)
    CALL(EventScr_GradoCh15_DualChoice)
    EVBIT_T(7)
LABEL(0xFF)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh15_TempleArrival[] = {
    ASMC(GradoCh15_CheckTempleArrival)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh15_DualChoice)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh15_PostAction[] = {
    ASMC(GradoCh15_CheckPostAction)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ENUF(EVFLAG_WIN)
    ENUT(EVFLAG_GAMEOVER)
    CALL(EventScr_GameOver)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh15_Ending[] = {
    ASMC(GradoCh15_CheckEndingEscortArrived)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ENUF(EVFLAG_WIN)
    ENUT(EVFLAG_GAMEOVER)
    CALL(EventScr_GameOver)
    GOTO(0xFF)
LABEL(0x1)
    MUSC(SONG_VICTORY)
    CALL(EventScr_GradoCh15_DualChoice)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_WHITE_CHAMBER)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH15_END_01) TEXTEND REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh15_RecordClearForEvent)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x30)
    MNC2(GRADO_CHAPTER_CH16)
LABEL(0xFF)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh15_DefeatAll[] = {
    ASMC(GradoCh15_CheckDefeatAllEscort)
    SVAL(EVT_SLOT_1, 2)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    ENUF(EVFLAG_WIN)
    ENUT(EVFLAG_GAMEOVER)
    CALL(EventScr_GameOver)
    GOTO(0xFF)
LABEL(0x1)
    SVAL(EVT_SLOT_1, 1)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    CALL(EventScr_GradoCh15_Ending)
    GOTO(0xFF)
LABEL(0x2)
    EVBIT_T(7)
LABEL(0xFF)
    ENDA
};

static CONST_DATA EventListScr sGradoCh15TurnEvents[] = {
    TURN(EVFLAG_TMP(22), EventScr_GradoCh15_MidNegotiation, 2, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh15_Turn4Omen, 4, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh15_Ending, 9, 0, FACTION_BLUE)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh15CharEvents[] = {
    CHAR(EVFLAG_TMP(22), EventScr_GradoCh15_MidNegotiation, 0, GRADO_CHAR_CH15_ENVOY)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh15Empty[] = { END_MAIN };
static CONST_DATA EventListScr sGradoCh15LocationEvents[] = {
    Seize(21, 7)
    Vendor(sGradoCh15VendorItems, 4, 2)
    LOCA(EVFLAG_TMP(21), EventScr_GradoCh15_ChestPhysic, 20, 2, TILE_COMMAND_CHEST)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh15MiscEvents[] = {
    AFEV(0, EventScr_GradoCh15_PostAction, 0)
    AREA(0, EventScr_GradoCh15_TempleArrival, 20, 6, 22, 8)
    AFEV(0, EventScr_GradoCh15_DefeatAll, EVFLAG_DEFEAT_ALL)
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA u8 sGradoCh15Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh15Events = {
    .turnBasedEvents = sGradoCh15TurnEvents,
    .characterBasedEvents = sGradoCh15CharEvents,
    .locationBasedEvents = sGradoCh15LocationEvents,
    .miscBasedEvents = sGradoCh15MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh15Empty,
    .specialEventsWhenDestSelected = sGradoCh15Empty,
    .specialEventsAfterUnitMoved = sGradoCh15Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh15Traps,
    .extraTrapsInHard = sGradoCh15Traps,
    .playerUnitsInNormal = sGradoCh15DeploySlots,
    .playerUnitsInHard = sGradoCh15DeploySlots,
    .beginningSceneEvents = EventScr_GradoCh15_Opening,
    .endingSceneEvents = EventScr_GradoCh15_Ending,
};
